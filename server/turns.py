"""Turn processor over a game directory of write-once JSON files.

Layout, mirroring mvp-implementation.md (local filesystem instead of S3):

    games/<game_id>/
        config.json                     scenario name + player list
        scenario.json                   frozen copy, so the game is self-contained
        state/<turn:04d>.json           complete world snapshot after <turn> turns
        orders/<turn:04d>/<player>.json orders submitted against state <turn>
        replay/<turn:04d>/<player>.json what happened producing state <turn>

Files are never rewritten: a turn is processed only when its next state does not
exist yet, and only once every listed player has submitted orders.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from sim import (CollapseNudge, apply_orders, initial_world, run_turn, scenario_from_dict,
                 world_from_dict, world_to_dict, replay_to_dict)


class WriteOnceError(RuntimeError):
    pass


class LocalStore:
    """The one storage boundary: JSON documents addressed by relative path."""

    def __init__(self, root):
        self.root = Path(root)

    def _p(self, rel: str) -> Path:
        return self.root / rel

    def exists(self, rel: str) -> bool:
        return self._p(rel).exists()

    def read(self, rel: str):
        return json.loads(self._p(rel).read_text())

    def write_once(self, rel: str, obj) -> None:
        p = self._p(rel)
        if p.exists():
            raise WriteOnceError(f"{rel} already exists")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, indent=1))
        tmp.rename(p)

    def list(self, rel: str) -> list[str]:
        p = self._p(rel)
        return sorted(c.name for c in p.iterdir()) if p.is_dir() else []


_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _check_id(kind: str, value: str) -> str:
    if not _ID.match(value or ""):
        raise ValueError(f"bad {kind} '{value}': use letters, digits, '-' or '_'")
    return value


def _t(turn: int) -> str:
    return f"{turn:04d}"


def new_game(store: LocalStore, game_id: str, scenario_data: dict, players=("p1",), seed: int = 0) -> None:
    _check_id("game id", game_id)
    for p in players:
        _check_id("player id", p)
    scenario = scenario_from_dict(scenario_data)
    store.write_once(f"{game_id}/scenario.json", scenario_data)
    store.write_once(f"{game_id}/config.json",
                     {"scenario": scenario.name, "players": list(players), "seed": seed})
    store.write_once(f"{game_id}/state/{_t(0)}.json",
                     world_to_dict(initial_world(scenario, seed=seed), scenario))


def load(store: LocalStore, game_id: str):
    _check_id("game id", game_id)
    data = store.read(f"{game_id}/scenario.json")
    return data, scenario_from_dict(data), store.read(f"{game_id}/config.json")


def current_turn(store: LocalStore, game_id: str) -> int:
    states = [n for n in store.list(f"{game_id}/state") if n.endswith(".json")]
    return max(int(n[:-5]) for n in states)


POPULATION = "person"


def goal_status(data: dict, turn: int, population: int) -> list[dict]:
    """Each scenario goal with whether it is met at `turn`.

    A scenario's optional "goals" list; today only {"type": "survive", "turns": N}:
    reach turn N with anyone left alive (the journey's length).
    """
    out = []
    for g in data.get("goals") or []:
        if g.get("type") == "survive":
            out.append({**g, "met": turn >= int(g["turns"]) and population > 0})
    return out


def ended(store: LocalStore, game_id: str):
    """The game-over record, or None while the game is running."""
    rel = f"{game_id}/ended.json"
    return store.read(rel) if store.exists(rel) else None


def submit_orders(store: LocalStore, game_id: str, player: str, turn: int, orders: list) -> None:
    """Record a player's orders against state `turn`. Validates before writing."""
    _, scenario, config = load(store, game_id)
    _check_id("player id", player)
    if player not in config["players"]:
        raise ValueError(f"player '{player}' is not in game '{game_id}'")
    if ended(store, game_id):
        raise ValueError("the game is over")
    if turn != current_turn(store, game_id):
        raise ValueError(f"turn {turn} is not the current turn")
    parsed = [CollapseNudge(o["location"], o["transform"]) for o in orders]
    # dry-run against the current state so a bad order is rejected at submission
    world = world_from_dict(store.read(f"{game_id}/state/{_t(turn)}.json"), scenario)
    apply_orders(world.copy(), scenario, parsed)
    store.write_once(f"{game_id}/orders/{_t(turn)}/{player}.json",
                     {"player": player, "turn": turn, "orders": orders})


def process_turn(store: LocalStore, game_id: str) -> bool:
    """Run the current turn if every player has submitted. Returns whether it ran."""
    data, scenario, config = load(store, game_id)
    turn = current_turn(store, game_id)
    pending = [p for p in config["players"]
               if not store.exists(f"{game_id}/orders/{_t(turn)}/{p}.json")]
    if pending:
        return False
    orders = []
    for p in config["players"]:  # fixed player order keeps insertion order deterministic
        for o in store.read(f"{game_id}/orders/{_t(turn)}/{p}.json")["orders"]:
            orders.append(CollapseNudge(o["location"], o["transform"]))
    world = world_from_dict(store.read(f"{game_id}/state/{_t(turn)}.json"), scenario)
    new, replay = run_turn(world, scenario, orders)
    rdict = replay_to_dict(replay, scenario)
    rdict["orders"] = [{"location": o.location_id, "transform": o.transform} for o in orders]
    rdict["state_before"] = world_to_dict(world, scenario)
    for p in config["players"]:  # per player, identical for now (fog of war later)
        store.write_once(f"{game_id}/replay/{_t(turn + 1)}/{p}.json", rdict)
    store.write_once(f"{game_id}/state/{_t(turn + 1)}.json", world_to_dict(new, scenario))
    pr = scenario.resource_index.get(POPULATION)
    pop = int(new.stock[:, pr].sum()) if pr is not None else 0
    goals = goal_status(data, turn + 1, pop)
    if pr is not None and pop == 0:
        store.write_once(f"{game_id}/ended.json",
                         {"turn": turn + 1, "outcome": "lost",
                          "reason": "Everyone is dead: the ship's population reached zero."})
    elif goals and all(g["met"] for g in goals):
        store.write_once(f"{game_id}/ended.json",
                         {"turn": turn + 1, "outcome": "arrived",
                          "reason": f"The ship has arrived with {pop} {'person' if pop == 1 else 'people'} aboard."})
    return True
