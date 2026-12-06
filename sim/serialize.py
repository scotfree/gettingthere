"""JSON round-trip for world state and replays (MVP build order step 1).

Names, not indices, go on disk: a saved world reads as resources-by-location and
stacks-of-transform-names, so it stays legible and survives a scenario that only
appends new resources. Pure: these functions build and read dicts; callers own I/O.
"""
from __future__ import annotations

import numpy as np

from .engine import Replay
from .scenario import Scenario
from .world import WorldState


def world_to_dict(world: WorldState, scenario: Scenario) -> dict:
    return {
        "scenario": scenario.name,
        "tick": int(world.tick),
        "seed": int(world.seed),
        "stock": {
            lid: {r: int(world.stock[l, ri]) for ri, r in enumerate(scenario.resources)
                  if world.stock[l, ri]}
            for l, lid in enumerate(scenario.location_ids)
        },
        "stacks": {
            lid: [scenario.transform_names[t] for t in world.priority[l]]
            for l, lid in enumerate(scenario.location_ids)
        },
    }


def world_from_dict(data: dict, scenario: Scenario) -> WorldState:
    stock = np.zeros((scenario.L, scenario.R), dtype=np.int64)
    for lid, counts in data["stock"].items():
        l = scenario.location_index[lid]
        for r, qty in counts.items():
            stock[l, scenario.resource_index[r]] = qty
    tindex = {n: i for i, n in enumerate(scenario.transform_names)}
    priority = [[tindex[n] for n in data["stacks"][lid]] for lid in scenario.location_ids]
    return WorldState(tick=int(data["tick"]), seed=int(data["seed"]), stock=stock, priority=priority)


def replay_to_dict(replay: Replay, scenario: Scenario) -> dict:
    return {
        "tick": int(replay.tick),
        "events": [
            {"location": e.location_id, "transform": e.transform, "count": int(e.count),
             "row": int(e.row),
             "imports": [[src, res, int(amt)] for src, res, amt in e.imports]}
            for e in replay.events
        ],
        "skipped": [
            {"location": k.location_id, "transform": k.transform, "row": int(k.row),
             "short": {r: [h, n] for r, (h, n) in k.short.items()}}
            for k in replay.skipped
        ],
        "stacks": {
            lid: [scenario.transform_names[t] for t in replay.stacks[l]]
            for l, lid in enumerate(scenario.location_ids)
        } if replay.stacks else {},
    }
