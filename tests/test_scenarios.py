"""Scenario-level checks: authored stacks, serialization, and turning-season's cycle."""
from pathlib import Path

from sim import (CollapseNudge, initial_world, load_scenario, run_turn, scenario_from_dict,
                 world_from_dict, world_to_dict)

DATA = Path(__file__).resolve().parent.parent / "scenarios_data"


def _key(w):
    return w.stock.tobytes(), tuple(map(tuple, w.priority))


def test_authored_stack_sets_row_multiplicity():
    sc = scenario_from_dict({
        "resources": ["air"],
        "transforms": [{"name": "air_storage", "inputs": {"air": 1}, "outputs": {"air": 1}}],
        "locations": [{"id": "a", "resources": {"air": 5}, "stack": [["air_storage", 3]]}],
        "evaluation_order": ["a"],
    })
    w, _ = run_turn(initial_world(sc), sc)
    assert int(w.stock[0, 0]) == 3


def test_turning_season_is_period_three():
    sc = load_scenario(DATA / "turning-season.json")
    w = initial_world(sc)
    seen = {}
    for i in range(30):
        k = _key(w)
        if k in seen:
            assert (seen[k], i - seen[k]) == (2, 3)
            break
        seen[k] = i
        w, _ = run_turn(w, sc)
    else:
        raise AssertionError("no cycle found")
    # non-trivial: food really moves around the cycle
    farm, food = sc.location_index["farm"], sc.resource_index["food"]
    foods = []
    for _ in range(3):
        foods.append(int(w.stock[farm, food]))
        w, _ = run_turn(w, sc)
    assert sorted(foods) == [5, 10, 18]


def test_world_json_round_trip():
    sc = load_scenario(DATA / "turning-season.json")
    w = initial_world(sc)
    for _ in range(4):
        w, _ = run_turn(w, sc)
    w2 = world_from_dict(world_to_dict(w, sc), sc)
    assert _key(w) == _key(w2) and w.tick == w2.tick
    a, _ = run_turn(w, sc, [CollapseNudge("farm", "food_storage")])
    b, _ = run_turn(w2, sc, [CollapseNudge("farm", "food_storage")])
    assert _key(a) == _key(b)
