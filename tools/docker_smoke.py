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
        data = {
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


def run(url, *args, expected=0):
    result = subprocess.run(
        [sys.executable, "app.py", *args],
        env=dict(os.environ, IMMICH_API_URL=url, IMMICH_API_KEY="fake"),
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
            assert db.execute("SELECT asset_id FROM asset_scores").fetchall() == [
                ("sample",)
            ]
            assert db.execute("SELECT COUNT(*) FROM album_mappings").fetchone() == (0,)
        run(url)
        assert calls.count(thumbnail) == 1
        run(url, "--force-rescore")
        assert calls.count(thumbnail) == 4
        Stub.fail_search = True
        assert "Unable to generate" in run(url, expected=1)
        assert not any(
            method != "GET" and path.startswith("/api/albums") for method, path in calls
        )
        server.shutdown()
    print("Offline CPU inference, cold/warm/forced dry-runs and HTTP failure passed")


if __name__ == "__main__":
    main()
