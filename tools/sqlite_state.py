"""Private SQLite backups and restores for the standard NAS deployment."""

import argparse
from contextlib import closing, contextmanager
from datetime import UTC, datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import time


class StateError(Exception):
    """Report a safe operational diagnostic."""


@contextmanager
def database_lock(deployment):
    """Use the same advisory lock as the scheduled scorer."""
    if not (deployment / "docker-compose.yml").is_file():
        raise StateError("Deployment directory must contain docker-compose.yml")
    directory = (deployment / "db").resolve()
    directory.mkdir(mode=0o700, exist_ok=True)
    with (directory / ".run.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise StateError("Database is locked by another run") from exc
        database = directory / "scorer.db"
        if database.is_symlink():
            raise StateError("Use the standard database file, not a file symlink")
        yield database


def readonly(path):
    if not path.is_file():
        raise StateError("SQLite database is missing")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def validate(conn):
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise StateError("SQLite integrity check failed")
    if not conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='album_mappings'"
    ).fetchone():
        raise StateError("Database has no Immich Highlights album mappings table")
    return conn.execute("PRAGMA user_version").fetchone()[0]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_database(source, destination):
    """SQLite's backup API copies committed pages, including pages in WAL."""
    deadline = time.monotonic() + 30

    def progress(status, _remaining, _total):
        if status != sqlite3.SQLITE_DONE and time.monotonic() >= deadline:
            raise StateError("SQLite copy timed out")

    source.backup(destination, pages=128, progress=progress)


def create_backup(database, bundle, library, image=None):
    """Publish the manifest last. An incomplete bundle cannot be restored."""
    try:
        bundle.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise StateError("Backup destination already exists") from exc
    copy = bundle / "scorer.db"
    copy.touch(mode=0o600, exist_ok=False)
    with closing(readonly(database)) as source, closing(sqlite3.connect(copy)) as dest:
        copy_database(source, dest)
        dest.execute("PRAGMA journal_mode=DELETE")
        schema_version = validate(dest)
    metadata = {
        "format": 1,
        "created_utc": datetime.now(UTC).isoformat(),
        "library": library,
        "image_digest": image,
        "sqlite_user_version": schema_version,
        "sha256": digest(copy),
    }
    temporary = bundle / ".manifest.json"
    temporary.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, bundle / "manifest.json")
    return metadata


def read_manifest(bundle, library):
    try:
        metadata = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StateError("Backup manifest is missing or invalid") from exc
    if not isinstance(metadata, dict) or metadata.get("format") != 1:
        raise StateError("Unsupported backup format")
    image = metadata.get("image_digest")
    if image is not None and (
        not isinstance(image, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", image)
    ):
        raise StateError("Backup image digest is invalid")
    if metadata.get("library") != library:
        raise StateError("Backup library label differs from the requested library")
    copy = bundle / "scorer.db"
    for suffix in ("-wal", "-shm", "-journal"):
        if copy.with_name(copy.name + suffix).exists():
            raise StateError("Backup is not a standalone database")
    if not copy.is_file() or digest(copy) != metadata.get("sha256"):
        raise StateError("Backup checksum mismatch")
    return copy, metadata


def restore(database, bundle, library, preserve=None, current_image=None):
    """Restore an isolated target or preserve and replace a valid database."""
    copy, metadata = read_manifest(bundle, library)
    with closing(readonly(copy)) as source:
        if validate(source) != metadata.get("sqlite_user_version"):
            raise StateError("Backup schema version does not match the manifest")
        if database.exists():
            if preserve is None:
                raise StateError("Target exists. Use an isolated target or --preserve")
            # Leave both the live database and its rollback copy available until
            # the backup API commits the replacement in one SQLite transaction.
            create_backup(database, preserve, library, current_image)
            with closing(sqlite3.connect(database)) as target:
                copy_database(source, target)
                validate(target)
        else:
            if preserve is not None:
                raise StateError("--preserve requires an existing target database")
            for suffix in ("-wal", "-shm", "-journal"):
                if database.with_name(database.name + suffix).exists():
                    raise StateError("Target has leftover SQLite sidecar files")
            with TemporaryDirectory(dir=database.parent) as directory:
                staged = Path(directory) / "scorer.db"
                staged.touch(mode=0o600, exist_ok=False)
                with closing(sqlite3.connect(staged)) as dest:
                    copy_database(source, dest)
                    dest.execute("PRAGMA journal_mode=DELETE")
                    validate(dest)
                # Publish without replacing a file created after the check.
                os.link(staged, database)
    return metadata


def image_digest(value):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("expected an image digest")
    return value


def library_label(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value):
        raise argparse.ArgumentTypeError("use a short library label")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    backup = commands.add_parser("backup")
    rollback = commands.add_parser("restore")
    for command in (backup, rollback):
        command.add_argument("deployment", type=Path)
        command.add_argument("bundle", type=Path)
        command.add_argument("--library", required=True, type=library_label)
    backup.add_argument("--image", type=image_digest)
    rollback.add_argument("--preserve", type=Path)
    rollback.add_argument("--current-image", type=image_digest)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        with database_lock(args.deployment) as database:
            if args.action == "backup":
                info = create_backup(database, args.bundle, args.library, args.image)
            else:
                info = restore(
                    database,
                    args.bundle,
                    args.library,
                    args.preserve,
                    args.current_image,
                )
    except StateError as exc:
        parser.exit(1, f"SQLite state operation failed: {exc}\n")
    except OSError, sqlite3.Error:
        parser.exit(1, "SQLite state operation failed. Check files and permissions.\n")
    image = info.get("image_digest")
    print(f"SQLite {args.action} verified. Image digest {image or 'not recorded'}")


if __name__ == "__main__":
    main()
