"""Backup and rollback using disposable SQLite databases and synthetic albums."""

from contextlib import closing
import fcntl
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from src.album_manager import AlbumManager
from src.db import (
    get_album_mapping,
    get_pending_additions,
    init_db,
    upsert_album_mapping,
)

LIBRARY = "test-library"
OLD_IMAGE = "sha256:" + "a" * 64
NEW_IMAGE = "sha256:" + "b" * 64


def deployment(path):
    path.mkdir()
    (path / "docker-compose.yml").write_text("services: {}\n")
    return path


def run(action, project, bundle, *args, library=LIBRARY):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.sqlite_state",
            action,
            str(project),
            str(bundle),
            "--library",
            library,
            *map(str, args),
        ],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=10,
    )


def state(path):
    with closing(sqlite3.connect(path)) as db:
        return (
            get_album_mapping(db, "week")["asset_ids"],
            get_pending_additions(db, "album-1"),
            db.execute("PRAGMA integrity_check").fetchone()[0],
        )


def test_wal_backup_restore_and_rollback_preserve_album_state(tmp_path):
    project = deployment(tmp_path / "source")
    database = project / "db" / "scorer.db"
    known_good = tmp_path / "known-good"
    preserved = tmp_path / "preserved"
    with closing(init_db(database)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        upsert_album_mapping(
            db, "week", "album-1", "album", ["old"], pending=["pending"]
        )
        assert (database.parent / "scorer.db-wal").stat().st_size > 0
        backup = run("backup", project, known_good, "--image", OLD_IMAGE)
        assert backup.returncode == 0, backup.stderr
        assert state(known_good / "scorer.db") == (["old"], {"pending"}, "ok")
        assert (
            json.loads((known_good / "manifest.json").read_text())["image_digest"]
            == OLD_IMAGE
        )
        upsert_album_mapping(db, "week", "album-1", "album", ["new"])
    isolated = deployment(tmp_path / "isolated")
    got = run("restore", isolated, known_good)
    assert got.returncode == 0 and OLD_IMAGE in got.stdout
    assert state(isolated / "db" / "scorer.db") == (["old"], {"pending"}, "ok")
    assert state(database) == (["new"], set(), "ok")
    refused = run("restore", project, known_good)
    assert refused.returncode == 1 and "Target exists" in refused.stderr
    rolled_back = run(
        "restore",
        project,
        known_good,
        "--preserve",
        preserved,
        "--current-image",
        NEW_IMAGE,
    )
    assert rolled_back.returncode == 0 and OLD_IMAGE in rolled_back.stdout
    assert state(database) == (["old"], {"pending"}, "ok")
    assert state(preserved / "scorer.db") == (["new"], set(), "ok")
    assert (
        json.loads((preserved / "manifest.json").read_text())["image_digest"]
        == NEW_IMAGE
    )


def test_restored_pending_update_resumes_without_readding_or_removing_manual(tmp_path):
    project = deployment(tmp_path / "source")
    database = project / "db" / "scorer.db"
    with closing(init_db(database)) as db:
        upsert_album_mapping(
            db, "week", "album-1", "album", ["old"], pending=["pending"]
        )
    backup = tmp_path / "backup"
    assert run("backup", project, backup).returncode == 0
    restored = deployment(tmp_path / "restored")
    assert run("restore", restored, backup).returncode == 0

    class Stub:
        dry_run = False
        members = {"old", "pending", "manual"}
        removals = []

        def get_album(self, key):
            assert key == "album-1"
            return {"id": key, "assets": [{"id": a} for a in self.members]}

        def remove_assets_from_album(self, key, assets):
            assert key == "album-1"
            self.removals.extend(assets)
            self.members.difference_update(assets)

    stub = Stub()
    restored_db = restored / "db" / "scorer.db"
    with closing(sqlite3.connect(restored_db)) as db:
        AlbumManager(stub, db).ensure_album("album", ["pending"], bucket="week")
        AlbumManager(stub, db).ensure_album("album", ["pending"], bucket="week")
        assert get_album_mapping(db, "week")["album_id"] == "album-1"
    assert stub.members == {"manual", "pending"}
    assert stub.removals == ["old"]
    assert state(restored_db) == (["pending"], set(), "ok")


def test_busy_wrong_library_and_tampered_backup_do_not_touch_target(tmp_path):
    project = deployment(tmp_path / "source")
    database = project / "db" / "scorer.db"
    init_db(database).close()
    backup = tmp_path / "backup"
    with (database.parent / ".run.lock").open("ab") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = run("backup", project, backup)
        assert result.returncode == 1 and "locked" in result.stderr
        assert not backup.exists()
    assert run("backup", project, backup).returncode == 0
    assert run("backup", project, backup).returncode == 1
    target = deployment(tmp_path / "target")
    wrong = run("restore", target, backup, library="other")
    assert wrong.returncode == 1 and "library label differs" in wrong.stderr
    with (backup / "scorer.db").open("ab") as stream:
        stream.write(b"damage")
    corrupt = run("restore", target, backup)
    assert corrupt.returncode == 1 and "checksum mismatch" in corrupt.stderr
    assert not (target / "db" / "scorer.db").exists()


@pytest.mark.parametrize("role", ["backup", "restore"])
def test_missing_inputs_leave_no_database(tmp_path, role):
    project = deployment(tmp_path / "source")
    result = run(role, project, tmp_path / "missing")
    assert result.returncode == 1
    assert not (project / "db" / "scorer.db").exists()
