"""Run via tools/test-docker in a disposable, network-disabled container."""

import io
import json
import os
import sqlite3
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

ASSET = {"id": "sample", "checksum": "fixed", "exifInfo": {"rating": 4}}
preview = io.BytesIO()
Image.new("RGB", (128, 128), "gray").save(preview, format="PNG")
calls = []
albums = {}


class Stub(BaseHTTPRequestHandler):
    fail_search = False

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        calls.append((self.command, path))
        if self.headers.get("x-api-key") != "fake":
            self.send_error(403)
            return
        if path == "/api/search/metadata" and self.fail_search:
            self.send_error(503)
            return
        if path.startswith("/api/albums") and self.command in ("PUT", "DELETE"):
            key = path.split("/")[3]
            ids = json.loads(self.rfile.read(int(self.headers["Content-Length"])))[
                "ids"
            ]
            if self.command == "PUT":
                albums[key].update(ids)
            else:
                albums[key].difference_update(ids)
        data = {
            **{
                f"/api/albums/{key}": {"id": key, "assets": [{"id": a} for a in ids]}
                for key, ids in albums.items()
            },
            "/api/search/metadata": {"assets": {"items": [ASSET]}},
            "/api/search/statistics": {"total": 1},
            "/api/assets/sample": ASSET,
            "/api/assets/sample/thumbnail": preview.getvalue(),
        }.get(path, [])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data if isinstance(data, bytes) else json.dumps(data).encode())

    do_POST = do_GET
    do_PUT = do_GET
    do_DELETE = do_GET


def run(url, *args, expected=0, dry_run=True):
    result = subprocess.run(
        [sys.executable, "app.py", *args],
        env=dict(
            os.environ,
            IMMICH_API_URL=url,
            IMMICH_API_KEY="fake",
            SCORER_DRY_RUN=str(dry_run).lower(),
        ),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == expected, result.stderr
    return result.stderr


def main():
    import torch
    from semantic_analysis import _load_yolo_model

    assert torch.version.cuda is None
    assert Path("/app/yolov8n.pt").is_file()
    for name in ("albums", "content_filters", "scoring"):
        assert Path(f"/app/{name}.toml").is_file()
    model = _load_yolo_model()
    assert len(model(Image.new("RGB", (128, 128)), device="cpu", verbose=False)) == 1
    with HTTPServer(("127.0.0.1", 0), Stub) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        thumbnail = ("GET", "/api/assets/sample/thumbnail")
        run(url)
        assert calls.count(thumbnail) == 1
        with sqlite3.connect(os.environ["SCORER_DB_PATH"]) as db:
            assert set(
                db.execute(
                    "SELECT asset_id, album_bucket FROM asset_scores "
                    "JOIN album_semantic_analysis USING(asset_id, album_bucket)"
                )
            ) == {
                ("sample", bucket)
                for bucket in ("last-week", "last-month", "last-year")
            }
            assert db.execute(
                "SELECT COUNT(*) FROM event_memberships "
                "WHERE selected=1 AND event_number IS NULL"
            ).fetchone() == (3,)
            assert db.execute("SELECT COUNT(*) FROM album_mappings").fetchone() == (0,)
            for bucket in ("last-week", "last-month", "last-year"):
                albums[bucket] = {"old", "manual"}
                db.execute(
                    "INSERT INTO album_mappings (album_id,bucket,asset_ids_json) "
                    "VALUES (?,?,?)",
                    (bucket, bucket, json.dumps(["old"])),
                )
        run(url)
        assert calls.count(thumbnail) == 1
        run(url, "--force-rescore")
        assert calls.count(thumbnail) == 2
        for path in ("/api/assets/sample", "/api/faces", "/api/duplicates"):
            assert calls.count(("GET", path)) == 3
        assert not any(
            method != "GET" and path.startswith("/api/albums") for method, path in calls
        )
        with sqlite3.connect(os.environ["SCORER_DB_PATH"]) as db:
            rows = db.execute("SELECT asset_ids_json FROM album_mappings").fetchall()
            assert [json.loads(row[0]) for row in rows] == [["old"]] * 3
        run(url, dry_run=False)
        run(url, dry_run=False)
        for key in albums:
            assert albums[key] == {"sample", "manual"}
            for method in ("PUT", "DELETE"):
                assert calls.count((method, f"/api/albums/{key}/assets")) == 1
        Stub.fail_search = True
        assert "Unable to generate" in run(url, expected=1)
        server.shutdown()
    print("Offline inference, dry-runs, sync, retry and HTTP failure passed")


if __name__ == "__main__":
    main()
