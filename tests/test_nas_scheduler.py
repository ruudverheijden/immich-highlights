"""Exercise the Task Scheduler wrapper with a temporary Compose project."""

import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

import pytest

WRAPPER = Path(__file__).resolve().parents[1] / "tools" / "run-scheduled"


@pytest.fixture
def deployment(tmp_path):
    project = tmp_path / "test project"
    project.mkdir()
    (project / "docker-compose.yml").write_text("services: {}\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if not shutil.which("flock"):
        # macOS has the same BSD kernel lock API but no util-linux binary.
        flock = bin_dir / "flock"
        flock.write_text(
            f"#!{sys.executable}\n"
            "import fcntl, sys\n"
            "assert sys.argv[1:4] == ['-n', '-E', '75']\n"
            "try:\n"
            "    fcntl.flock(int(sys.argv[4]), fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
            "except BlockingIOError:\n"
            "    sys.exit(75)\n"
        )
        flock.chmod(0o700)
    docker = bin_dir / "docker"
    docker.write_text(f"#!{sys.executable}\n" """import json, os, sqlite3, sys, time
from pathlib import Path

path = Path.cwd()
with (path / "calls.jsonl").open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if "--images" in sys.argv:
    print(os.environ.get("TEST_IMAGE_NAME", "test-image"))
    sys.exit(0)
if "--environment" in sys.argv:
    print("IMMICH_API_KEY=PRIVATE-example")
    if os.environ.get("TEST_DRY_RUN") is not None:
        print("SCORER_DRY_RUN=" + os.environ["TEST_DRY_RUN"])
    sys.exit(0)
if sys.argv[1:3] == ["image", "inspect"]:
    print("sha256:" + "a" * 64)
    sys.exit(0)
if "run" not in sys.argv:
    sys.exit(0)
print("PRIVATE-scorer-output", file=sys.stderr)
if os.environ.get("TEST_HOLD_LOCK"):
    (path / "ready").touch()
    deadline = time.monotonic() + 10
    while not (path / "release").exists() and time.monotonic() < deadline:
        time.sleep(0.01)
result = int(os.environ.get("TEST_JOB_EXIT", "0"))
if result:
    sys.exit(result)
with sqlite3.connect(path / "db" / "scorer.db") as db:
    db.execute("CREATE TABLE IF NOT EXISTS runs (finished INTEGER)")
    db.execute("INSERT INTO runs VALUES (1)")
""")
    docker.chmod(0o700)
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    return project, env


def test_preflight_validates_without_starting_service(deployment):
    project, env = deployment
    result = subprocess.run(
        [WRAPPER, "--check", project], env=env, capture_output=True, timeout=10
    )
    assert result.returncode == 0, result.stderr
    assert b"Preflight passed" in result.stdout
    assert not (project / "db" / "scorer.db").exists()
    calls = [
        json.loads(line) for line in (project / "calls.jsonl").read_text().splitlines()
    ]
    assert all("run" not in call for call in calls)


def test_job_exit_is_preserved_and_failure_releases_lock(deployment):
    project, env = deployment
    failed = subprocess.run(
        [WRAPPER, project], env=dict(env, TEST_JOB_EXIT="17"), timeout=10
    )
    assert failed.returncode == 17
    assert not (project / "db" / "scorer.db").exists()
    subprocess.run([WRAPPER, project], env=env, check=True, timeout=10)
    calls = [
        json.loads(line) for line in (project / "calls.jsonl").read_text().splitlines()
    ]
    runs = [call for call in calls if "run" in call]
    assert len(runs) == 2 and runs[0] == runs[1]
    assert runs[0][0:5] == [
        "compose",
        "--project-directory",
        str(project),
        "-f",
        "docker-compose.yml",
    ]
    assert runs[0][5:11] == ["run", "--rm", "-T", "--pull", "never", "--name"]
    assert runs[0][-1] == "photo-scorer"


def test_overlapping_run_skips_even_through_directory_alias(deployment, tmp_path):
    project, env = deployment
    alias = tmp_path / "alias"
    alias.symlink_to(project, target_is_directory=True)
    monitor = project / "db" / ".scheduler"
    monitor.mkdir(parents=True)
    marker = monitor / "last-live-success"
    marker.write_text("1700000000\n")
    with subprocess.Popen(
        [WRAPPER, project], env=dict(env, TEST_HOLD_LOCK="true", TEST_DRY_RUN="false")
    ) as first:
        try:
            deadline = time.monotonic() + 5
            while not (project / "ready").exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert (project / "ready").exists()
            skipped = subprocess.run(
                [WRAPPER, alias], env=env, capture_output=True, timeout=5
            )
            assert skipped.returncode == 0
            assert b"another scheduled run" in skipped.stdout
            assert not (project / "db" / "scorer.db").exists()
            assert "outcome=skipped" in (monitor / "last-skipped.log").read_text()
            assert marker.read_text() == "1700000000\n"
        finally:
            (project / "release").touch()
        assert first.wait(timeout=10) == 0
    assert int(marker.read_text()) > 1700000000
    with sqlite3.connect(project / "db" / "scorer.db") as db:
        assert db.execute("SELECT COUNT(*) FROM runs").fetchone() == (1,)
    calls = [
        json.loads(line) for line in (project / "calls.jsonl").read_text().splitlines()
    ]
    assert sum("run" in call for call in calls) == 1


def test_monitoring_missing_stale_failure_and_recovery(deployment):
    project, env = deployment
    monitor = project / "db" / ".scheduler"
    marker = monitor / "last-live-success"

    def run(*options, **settings):
        return subprocess.run(
            [WRAPPER, *options, project],
            env=dict(env, **settings),
            capture_output=True,
            text=True,
            timeout=10,
        )

    missing = run("--watch")
    assert missing.returncode == 1 and "no successful live run" in missing.stderr

    dry = run(TEST_DRY_RUN="true")
    assert dry.returncode == 0 and not dry.stderr
    assert "outcome=dry-success" in dry.stdout
    assert not marker.exists()
    assert run("--watch").returncode == 1

    live = run(TEST_DRY_RUN="false")
    assert live.returncode == 0 and "outcome=live-success" in live.stdout
    assert run("--watch").returncode == 0
    assert "image=sha256:" + "a" * 64 in (monitor / "last-live-success.log").read_text()

    old = str(int(time.time()) - 37 * 3600)
    marker.write_text(old + "\n")
    stale = run("--watch")
    assert stale.returncode == 1 and "last 36 hours" in stale.stderr

    failed = run(TEST_DRY_RUN="false", TEST_JOB_EXIT="17")
    assert failed.returncode == 17 and "stage=scorer exit=17" in failed.stderr
    assert marker.read_text().strip() == old
    assert "outcome=failed" in (monitor / "last-failed.log").read_text()
    assert "PRIVATE" not in failed.stdout + failed.stderr + dry.stdout + live.stdout

    assert run(TEST_DRY_RUN="true").returncode == 0
    assert marker.read_text().strip() == old
    assert run("--watch").returncode == 1

    invalid = run(TEST_DRY_RUN="INVALID-PRIVATE")
    assert invalid.returncode == 78 and "PRIVATE" not in invalid.stderr
    assert marker.read_text().strip() == old

    assert run(TEST_DRY_RUN="false").returncode == 0
    assert run("--watch").returncode == 0
    marker.write_text("invalid\n")
    broken = run("--watch")
    assert broken.returncode == 1 and "invalid live-run timestamp" in broken.stderr


def test_release_overlay_requires_digest_and_uses_same_lock(deployment):
    project, env = deployment
    (project / "docker-compose.release.yml").write_text("services: {}\n")
    tagged = subprocess.run(
        [WRAPPER, project], env=env, capture_output=True, timeout=10
    )
    assert tagged.returncode == 78
    assert b"pinned by digest" in tagged.stderr
    assert not (project / "db" / "scorer.db").exists()
    pinned = "ghcr.io/example/highlights@sha256:" + "f" * 64
    subprocess.run(
        [WRAPPER, project],
        env=dict(env, TEST_IMAGE_NAME=pinned),
        check=True,
        timeout=10,
    )
    calls = [
        json.loads(line) for line in (project / "calls.jsonl").read_text().splitlines()
    ]
    assert [call for call in calls if "run" in call][0][5:7] == [
        "-f",
        "docker-compose.release.yml",
    ]
    assert (project / "db" / ".run.lock").is_file()
