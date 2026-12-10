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


# ---------- persistence: inertia, repeat rows, and First Flight ----------

def _tiny(persistence):
    return scenario_from_dict({
        "persistence": persistence, "resources": ["person", "stores", "waste"],
        "transforms": [
            {"name": "eat", "inputs": {"person": 1, "stores": 1}, "outputs": {"person": 1, "waste": 1}, "repeat": True},
            {"name": "starve", "inputs": {"person": 1}, "outputs": {"waste": 1}, "repeat": True}],
        "locations": [{"id": "a", "resources": {"person": 5, "stores": 3, "waste": 1}}],
        "evaluation_order": ["a"]})


def test_repeat_rows_and_inertia():
    sc = _tiny("inertia")
    w, rp = run_turn(initial_world(sc), sc)
    assert [(e.transform, e.count) for e in rp.events] == [("eat", 3), ("starve", 2)]
    assert w.stock[0].tolist() == [3, 0, 6]          # nothing vanished: 9 tokens of matter before and after
    w, rp = run_turn(w, sc)
    assert w.stock[0].tolist() == [0, 0, 9]          # no food: everyone starves, into waste
    # under decay, untouched waste would vanish
    sc = _tiny("decay")
    w, _ = run_turn(initial_world(sc), sc)
    assert w.stock[0].tolist() == [3, 0, 5]


def _ff_key(sc, w):
    st = w.stock.copy()
    st[:, sc.resource_index["fuel"]] = 0                 # the voyage's clock runs down monotonically
    st[sc.location_index["space"]] = 0                   # and space only ever piles up heat
    return st.tobytes(), tuple(map(tuple, w.priority))


def _ff(**hall):
    import json
    data = json.loads((DATA / "first-flight.json").read_text())
    data["locations"][[l["id"] for l in data["locations"]].index("hall")]["resources"].update(hall)
    return scenario_from_dict(data)


def test_first_flight_conserves_matter_and_settles():
    sc = load_scenario(DATA / "first-flight.json")
    matter = [sc.resource_index[r] for r in ("person", "life", "stores", "waste")]
    w = initial_world(sc)
    total = int(w.stock[:, matter].sum())
    seen = {}
    for t in range(150):
        assert int(w.stock[:, matter].sum()) == total    # a closed ship: matter only changes form
        k = _ff_key(sc, w)
        if k in seen:
            break
        seen[k] = t
        w, _ = run_turn(w, sc)
    assert (seen[k], t - seen[k]) == (2, 2)              # breathes on a two-turn cycle from turn 2
    assert int(w.stock[:, sc.resource_index["person"]].sum()) == 7


def test_first_flight_crew_settles_at_seven_from_any_start():
    for crew in (2, 3, 12):
        sc = _ff(person=crew)
        w = initial_world(sc)
        for _ in range(40):
            w, _ = run_turn(w, sc)
        assert int(w.stock[:, sc.resource_index["person"]].sum()) == 7, crew


def test_first_flight_nudges_trade_the_farm_for_people():
    sc = load_scenario(DATA / "first-flight.json")
    hall, n, life, person = sc.location_index["hall"], sc.resource_index["nudge"], sc.resource_index["life"], sc.resource_index["person"]
    out = {}
    for verb in ("harvest", "recycle"):
        w = initial_world(sc)
        for _ in range(60):
            w, _ = run_turn(w, sc, [CollapseNudge("hall", verb)] * int(w.stock[hall, n]))
        out[verb] = (int(w.stock[:, person].sum()), int(w.stock[:, life].sum()))
    assert out["harvest"] == (2, 0)      # over-harvest: the farm is eaten, two live on the recycler
    assert out["recycle"] == (13, 0)     # the recycler takes the farm's fertilizer: more people, all on power


def test_first_flight_overheats_without_enough_radiator():
    import json
    data = json.loads((DATA / "first-flight.json").read_text())
    hull = [l["id"] for l in data["locations"]].index("hull")
    data["locations"][hull]["stack"] = [["conduct", 10]]   # 12 heat a turn, room to shed 10
    sc = scenario_from_dict(data)
    w = initial_world(sc)
    for t in range(300):
        w, _ = run_turn(w, sc)
        if not w.stock[:, sc.resource_index["person"]].sum():
            break
    assert 150 < t < 300                                   # a slow cook, not a sudden death
