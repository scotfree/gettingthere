"""Local dev server: serves the client and a tiny JSON API over the turn processor.

    python -m server            # http://127.0.0.1:8765
    python -m server --port 9000 --games ./games

Standard library only. Single-user, localhost, no auth: a stand-in for the
S3 + Lambda deployment in mvp-implementation.md, with the same file layout.
"""
from __future__ import annotations

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import turns

ROOT = Path(__file__).resolve().parent.parent
CLIENT = ROOT / "client"
SCENARIOS = ROOT / "scenarios_data"


def scenario_files() -> dict[str, Path]:
    return {p.stem: p for p in sorted(SCENARIOS.glob("*.json"))}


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

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _route(self, method: str):
        parts = [p for p in self.path.split("?")[0].split("/") if p]
        try:
            if method == "GET" and not parts:
                return self._send(200, (CLIENT / "index.html").read_bytes(), "text/html; charset=utf-8")
            if method == "GET" and len(parts) == 1 and parts[0] in ("logo.svg", "favicon.svg"):
                return self._send(200, (CLIENT / parts[0]).read_bytes(), "image/svg+xml")
            if parts[:1] != ["api"]:
                return self._send(404, {"error": "not found"})
            parts = parts[1:]
            if method == "GET" and parts == ["scenarios"]:
                out = []
                for stem, p in scenario_files().items():
                    try:
                        d = json.loads(p.read_text())
                        turns.scenario_from_dict(d)
                        out.append({"file": stem, "name": d.get("name", stem),
                                    "description": d.get("description", ""), "ok": True})
                    except Exception as e:  # show broken scenarios rather than hide them
                        out.append({"file": stem, "name": stem, "description": str(e), "ok": False})
                return self._send(200, out)
            if parts == ["games"]:
                if method == "GET":
                    games = []
                    for g in self.store.list(""):
                        if self.store.exists(f"{g}/config.json"):
                            cfg = self.store.read(f"{g}/config.json")
                            games.append({"id": g, "scenario": cfg["scenario"],
                                          "turn": turns.current_turn(self.store, g)})
                    return self._send(200, games)
                body = self._body()
                files = scenario_files()
                if body.get("scenario") not in files:
                    return self._send(400, {"error": "unknown scenario"})
                gid = body.get("id") or f"{body['scenario']}-{time.strftime('%Y%m%d-%H%M%S')}"
                data = json.loads(files[body["scenario"]].read_text())
                turns.new_game(self.store, gid, data, players=body.get("players") or ["p1"])
                return self._send(200, {"id": gid})
            if len(parts) >= 2 and parts[0] == "games":
                gid = parts[1]
                data, scenario, config = turns.load(self.store, gid)
                cur = turns.current_turn(self.store, gid)
                if method == "GET" and len(parts) == 2:
                    history = [self.store.read(f"{gid}/state/{n:04d}.json")["stock"] for n in range(cur + 1)]
                    return self._send(200, {"id": gid, "scenario": data, "config": config,
                                            "turn": cur, "history": history,
                                            "ended": turns.ended(self.store, gid)})
                if method == "GET" and len(parts) == 4 and parts[2] == "turn":
                    n = int(parts[3])
                    if not 0 <= n <= cur:
                        return self._send(404, {"error": "no such turn"})
                    state = self.store.read(f"{gid}/state/{n:04d}.json")
                    player = config["players"][0]
                    rp = f"{gid}/replay/{n:04d}/{player}.json"
                    replay = self.store.read(rp) if self.store.exists(rp) else None
                    return self._send(200, {"turn": n, "state": state, "replay": replay})
                if method == "POST" and parts[2:] == ["orders"]:
                    body = self._body()
                    player = body.get("player") or config["players"][0]
                    turns.submit_orders(self.store, gid, player, int(body["turn"]), body.get("orders", []))
                    ran = turns.process_turn(self.store, gid)
                    return self._send(200, {"processed": ran, "turn": turns.current_turn(self.store, gid)})
            return self._send(404, {"error": "not found"})
        except (ValueError, KeyError, turns.WriteOnceError, FileNotFoundError) as e:
            return self._send(400, {"error": str(e)})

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
