"""Getting There — pure deterministic simulation core.

No I/O, no framework, no ambient randomness: a library that turns
(world, scenario, orders) into (world', replay).
"""
from .engine import FireEvent, Replay, process_location, run_turn
from .orders import CollapseNudge, apply_orders
from .scenario import Scenario, load_scenario, scenario_from_dict
from .world import WorldState, initial_world
from .serialize import replay_to_dict, world_from_dict, world_to_dict

__all__ = [
    "Scenario",
    "load_scenario",
    "scenario_from_dict",
    "WorldState",
    "initial_world",
    "CollapseNudge",
    "apply_orders",
    "run_turn",
    "process_location",
    "Replay",
    "FireEvent",
    "world_to_dict",
    "world_from_dict",
    "replay_to_dict",
]
