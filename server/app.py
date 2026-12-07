"""Local dev server: serves the client and exposes server/api.py over HTTP.

    python -m server            # http://127.0.0.1:8765
    python -m server --port 9000 --games ./games

Standard library only. Single-user, no auth. All game logic lives in api.py so
the same calls can run here, on a remote host, or in the browser (client/worker.js).
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import api, turns

ROOT = Path(__file__).resolve().parent.parent
CLIENT = ROOT / "client"
SCENARIOS = ROOT / "scenarios_data"
STATIC = {"logo.svg": "image/svg+xml", "favicon.svg": "image/svg+xml", "worker.js": "text/javascript",
          "talk.js": "text/javascript"}
IMAGE_TYPES = {"svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def _images() -> set[str]:
    """Scenario images (e.g. a deck-plan background) that sit beside the scenario JSON."""
    return {p.name for p in SCENARIOS.iterdir() if p.suffix[1:] in IMAGE_TYPES}


class Handler(BaseHTTPRequestHandler):
    store: turns.LocalStore = None  # set in main()

    def log_message(self, fmt, *args):  # quieter console
        pass

    def _send(self, code: int, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _route(self, method: str):
        parts = [p for p in self.path.split("?")[0].split("/") if p]
        if method == "GET" and not parts:
            return self._send(200, (CLIENT / "index.html").read_bytes(), "text/html; charset=utf-8")
        if method == "GET" and len(parts) == 1 and parts[0] in STATIC:
            return self._send(200, (CLIENT / parts[0]).read_bytes(), STATIC[parts[0]])
        if method == "GET" and len(parts) == 2 and parts[0] == "scenarios" and parts[1] in _images():
            ext = parts[1].rsplit(".", 1)[1]
            return self._send(200, (SCENARIOS / parts[1]).read_bytes(), IMAGE_TYPES[ext])
        if parts[:1] != ["api"]:
            return self._send(404, {"error": "not found"})
        body = None
        if method == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        status, payload = api.handle(self.store, SCENARIOS, method, "/".join(parts[1:]), body)
        return self._send(status, payload)

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Getting There local game server")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--games", default=str(ROOT / "games"))
    a = ap.parse_args(argv)
    Path(a.games).mkdir(parents=True, exist_ok=True)
    Handler.store = turns.LocalStore(a.games)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Getting There: http://{a.host}:{a.port}  (games in {a.games})")
    srv.serve_forever()
