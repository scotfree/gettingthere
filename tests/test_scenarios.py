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


def test_arky_type_boom_and_bust():
    """Four stocks (+ nudge) and a ring of lanes: delay alone yields a 28-turn boom/bust."""
    sc = load_scenario(DATA / "arky-type.json")
    assert set(sc.resources) == {"person", "plant", "air", "food", "nudge"}
    w = initial_world(sc)
    seen, hist = {}, []
    for i in range(100):
        k = _key(w)
        if k in seen:
            assert (seen[k], i - seen[k]) == (3, 28)
            break
        seen[k] = i
        hist.append(w.stock.copy())
        w, _ = run_turn(w, sc)
    else:
        raise AssertionError("no cycle found")
    p = sc.resource_index["person"]
    people = [int(h[:, p].sum()) for h in hist[3:]]
    assert min(people) == 3 and max(people) == 10


def test_arky_type_grow_nudge_steadies_colony():
    sc = load_scenario(DATA / "arky-type.json")
    w = initial_world(sc)
    g, n, p = sc.location_index["garden"], sc.resource_index["nudge"], sc.resource_index["person"]
    people = []
    for _ in range(120):
        w, _ = run_turn(w, sc, [CollapseNudge("garden", "grow")] * int(w.stock[g, n]))
        people.append(int(w.stock[:, p].sum()))
    assert min(people[-28:]) >= 9


def test_big_mess_collapses_unless_gardens_are_nudged():
    """10x10 deck: falls to zero untouched, holds if every garden nudge buys a grow row."""
    import json
    data = json.loads((DATA / "big-mess.json").read_text())
    sc = scenario_from_dict(data)
    assert len(sc.location_ids) == 100
    gardens = [l["id"] for l in data["locations"] if l["kind"] == "garden"]
    p, n = sc.resource_index["person"], sc.resource_index["nudge"]

    def play(nudge):
        w = initial_world(sc)
        for _ in range(80):
            orders = [CollapseNudge(g, "grow") for g in gardens
                      for _ in range(int(w.stock[sc.location_index[g], n]))] if nudge else []
            w, _ = run_turn(w, sc, orders)
        return int(w.stock[:, p].sum())

    assert play(False) == 0
    assert play(True) >= 20
