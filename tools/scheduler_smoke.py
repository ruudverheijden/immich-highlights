"""Run the scheduler against real Compose and an isolated synthetic Immich."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time

TOOLS = Path(__file__).resolve().parent
STUB = """import time
from http.server import HTTPServer
from pathlib import Path
from docker_smoke import Stub

control = Path("/control")
class SchedulerStub(Stub):
    def do_GET(self):
        if self.path == "/api/search/metadata":
            (control / "entered").touch()
            deadline = time.monotonic() + 30
            while (control / "hold").exists() and time.monotonic() < deadline:
                time.sleep(0.02)
        self.fail_search = (control / "fail").exists()
        return super().do_GET()
    do_POST = do_GET

with HTTPServer(("0.0.0.0", 2283), SchedulerStub) as server:
    (control / "ready").touch()
    server.serve_forever()
"""


def wait_for(path):
    deadline = time.monotonic() + 25
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert path.exists(), f"Stub did not reach {path.name}"


def smoke(image):
    with tempfile.TemporaryDirectory(prefix="highlights-schedule-") as directory:
        project = Path(directory)
        control = project / "control"
        control.mkdir()
        (project / "stub.py").write_text(STUB)
        (project / "docker_smoke.py").write_text(
            (TOOLS / "docker_smoke.py").read_text()
        )
        # JSON is a valid Compose file and avoids host YAML dependencies.
        config = {
            "networks": {"default": {"internal": True}},
            "services": {
                "photo-scorer": {
                    "image": image,
                    "environment": {
                        "SCORER_DB_PATH": "/app/db/scorer.db",
                        "IMMICH_API_URL": "http://stub:2283",
                        "IMMICH_API_KEY": "fake",
                        "SCORER_DRY_RUN": "true",
                    },
                    "volumes": ["./db:/app/db"],
                },
                "stub": {
                    "image": image,
                    "command": ["python", "/fixture/stub.py"],
                    "volumes": [
                        "./stub.py:/fixture/stub.py:ro",
                        "./docker_smoke.py:/fixture/docker_smoke.py:ro",
                        "./control:/control",
                    ],
                },
            },
        }
        (project / "docker-compose.yml").write_text(json.dumps(config))
        # Keep the caller's Docker context, but give Compose its own project.
        env = dict(os.environ, COMPOSE_PROJECT_NAME=project.name)
        compose = ["docker", "compose", "-f", str(project / "docker-compose.yml")]
        wrapper = [TOOLS / "run-scheduled", project]
        try:
            subprocess.run(
                [*compose, "up", "-d", "--no-build", "stub"],
                env=env,
                check=True,
                timeout=60,
            )
            wait_for(control / "ready")
            subprocess.run([wrapper[0], "--check", project], env=env, check=True)
            (control / "hold").touch()
            with subprocess.Popen(wrapper, env=env) as first:
                try:
                    wait_for(control / "entered")
                    skip = subprocess.run(
                        wrapper, env=env, capture_output=True, timeout=10
                    )
                    assert (
                        skip.returncode == 0 and b"another scheduled run" in skip.stdout
                    )
                finally:
                    (control / "hold").unlink()
                assert first.wait(timeout=120) == 0
            database = (project / "db" / "scorer.db").as_uri() + "?mode=ro"
            with sqlite3.connect(database, uri=True) as db:
                assert db.execute("SELECT COUNT(*) FROM asset_scores").fetchone() == (
                    3,
                )
                assert db.execute("SELECT COUNT(*) FROM album_mappings").fetchone() == (
                    0,
                )
            (control / "fail").touch()
            failed = subprocess.run(wrapper, env=env, timeout=60, capture_output=True)
            assert failed.returncode == 1
            assert b"stage=scorer exit=1" in failed.stderr
            watch = subprocess.run(
                [wrapper[0], "--watch", project],
                env=env,
                capture_output=True,
                timeout=10,
            )
            assert watch.returncode == 1 and b"no successful live run" in watch.stderr
            state = project / "db" / ".scheduler"
            assert "outcome=failed" in (state / "last-failed.log").read_text()
            assert not (state / "last-live-success").exists()
            (control / "fail").unlink()
            subprocess.run(wrapper, env=env, check=True, timeout=60)
        finally:
            subprocess.run(
                [*compose, "down", "--remove-orphans"], env=env, check=True, timeout=60
            )
    print("Scheduler passed preflight, lock contention, exit status and retry")


if __name__ == "__main__":
    smoke(sys.argv[1])
