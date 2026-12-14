"""The game API as plain function calls: (method, path, body) -> (status, payload).

This is the whole "server". It knows nothing about HTTP, sockets or browsers, so
the same code runs behind every transport:

  - server/app.py        : a stdlib HTTP server (local dev, or a real remote host)
  - client/worker.js     : inside the browser, in a Web Worker via Pyodide (the
                           static GitHub Pages build), talking to the page by messages

Storage is whatever LocalStore root it is given (a directory on disk, or an
IndexedDB-backed directory in the browser); scenarios come from a directory of
JSON files. Paths are the API paths without the "/api" prefix, e.g. "games/g1/turn/3".
"""
from __future__ import annotations

import json
import re
import time
import zlib
from pathlib import Path

from . import turns


def _scenario_files(scenarios_dir) -> dict[str, Path]:
    return {p.stem: p for p in sorted(Path(scenarios_dir).glob("*.json"))}


def _seed(gid: str, body: dict) -> int:
    """A game's luck (only `draw` rows use it): the body's seed if given, else one taken from the game id."""
    seed = body.get("seed")
    return seed if isinstance(seed, int) and not isinstance(seed, bool) else zlib.crc32(gid.encode())


def handle(store: turns.LocalStore, scenarios_dir, method: str, path: str, body=None):
    """Route one API call. Returns (status_code, json-serialisable payload)."""
    parts = [p for p in path.split("?")[0].split("/") if p]
    body = body or {}
    try:
        if method == "GET" and parts == ["scenarios"]:
            out = []
            for stem, p in _scenario_files(scenarios_dir).items():
                try:
                    d = json.loads(p.read_text())
                    turns.scenario_from_dict(d)
                    out.append({"file": stem, "name": d.get("name", stem),
                                "description": d.get("description", ""), "goals": d.get("goals", []),
                                "ok": True})
                except Exception as e:  # show broken scenarios rather than hide them
                    out.append({"file": stem, "name": stem, "description": str(e), "ok": False})
            return 200, out
        if parts == ["games"]:
            if method == "GET":
                games = []
                for g in store.list(""):
                    if store.exists(f"{g}/config.json"):
                        cfg = store.read(f"{g}/config.json")
                        games.append({"id": g, "scenario": cfg["scenario"],
                                      "turn": turns.current_turn(store, g)})
                return 200, games
            if body.get("from"):  # restart: a fresh game from another game's own copy of its scenario
                src = body["from"]
                if not store.exists(f"{src}/scenario.json"):
                    return 404, {"error": "no such game"}
                stem = re.sub(r"-\d{8}-\d{6}$", "", src)
                gid = body.get("id") or f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}"
                if store.exists(f"{gid}/config.json"):
                    return 409, {"error": "game exists"}
                turns.new_game(store, gid, store.read(f"{src}/scenario.json"),
                               players=store.read(f"{src}/config.json")["players"], seed=_seed(gid, body))
                return 200, {"id": gid}
            files = _scenario_files(scenarios_dir)
            if body.get("scenario") not in files:
                return 400, {"error": "unknown scenario"}
            gid = body.get("id") or f"{body['scenario']}-{time.strftime('%Y%m%d-%H%M%S')}"
            data = json.loads(files[body["scenario"]].read_text())
            turns.new_game(store, gid, data, players=body.get("players") or ["p1"], seed=_seed(gid, body))
            return 200, {"id": gid}
        if len(parts) >= 2 and parts[0] == "games":
            gid = parts[1]
            data, scenario, config = turns.load(store, gid)
            cur = turns.current_turn(store, gid)
            if method == "GET" and len(parts) == 2:
                history = [store.read(f"{gid}/state/{n:04d}.json")["stock"] for n in range(cur + 1)]
                return 200, {"id": gid, "scenario": data, "config": config, "turn": cur,
                             "history": history, "ended": turns.ended(store, gid)}
            if method == "GET" and len(parts) == 4 and parts[2] == "turn":
                n = int(parts[3])
                if not 0 <= n <= cur:
                    return 404, {"error": "no such turn"}
                state = store.read(f"{gid}/state/{n:04d}.json")
                player = config["players"][0]
                rp = f"{gid}/replay/{n:04d}/{player}.json"
                return 200, {"turn": n, "state": state,
                             "replay": store.read(rp) if store.exists(rp) else None}
            if method == "POST" and parts[2:] == ["orders"]:
                player = body.get("player") or config["players"][0]
                turns.submit_orders(store, gid, player, int(body["turn"]), body.get("orders", []))
                ran = turns.process_turn(store, gid)
                return 200, {"processed": ran, "turn": turns.current_turn(store, gid)}
        return 404, {"error": "not found"}
    except (ValueError, KeyError, turns.WriteOnceError, FileNotFoundError) as e:
        return 400, {"error": str(e)}


def handle_json(store, scenarios_dir, method: str, path: str, body_json: str = "") -> str:
    """JSON-in, JSON-out wrapper for transports that pass strings (the browser worker)."""
    status, payload = handle(store, scenarios_dir, method, path, json.loads(body_json) if body_json else None)
    return json.dumps({"status": status, "body": payload})
