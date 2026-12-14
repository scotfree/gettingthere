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


# ---------- rescue variants: crash untouched, a few nudges restore the base attractor ----------

def _attractor(sc, w, turns, plan=None, mono=()):
    """Run until the state repeats (ignoring monotone stocks); return (period, people range in the cycle, dead)."""
    plan = plan or {}
    P = sc.resource_index["person"]
    seen, pops = {}, []
    for t in range(turns):
        st = w.stock.copy()
        for r in mono:
            st[:, sc.resource_index[r]] = 0
        if "space" in sc.location_index:
            st[sc.location_index["space"]] = 0
        k = st.tobytes(), tuple(map(tuple, w.priority))
        pops.append(int(w.stock[:, P].sum()))
        if k in seen:
            cyc = pops[seen[k]:t]
            return t - seen[k], (min(cyc), max(cyc))
        seen[k] = t
        w, _ = run_turn(w, sc, [CollapseNudge(l, tr) for l, tr in plan.get(t, [])])
    raise AssertionError("no cycle")


def test_rescue_variants_crash_alone_and_recover_with_their_nudges():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen", DATA.parent / "tools" / "gen_rescue_variants.py")
    gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
    for key, v in gen.VARIANTS.items():
        mono = ("fuel",) if v["base"] == "first-flight" else ()
        base = load_scenario(DATA / f"{v['base']}.json")
        sc = load_scenario(DATA / f"{key}.json")
        assert sc.name == v["name"]                                  # the file on disk matches the generator
        goal = gen.build(key)["goals"][0]["turns"]
        period, rng = _attractor(sc, initial_world(sc), goal + 300, mono=mono)
        assert rng == (0, 0), key                                    # untouched: everyone dies
        w = initial_world(sc)
        for t in range(goal):                                        # ...before the goal
            w, _ = run_turn(w, sc)
        assert not w.stock[:, sc.resource_index["person"]].sum(), key
        plan = {int(t): [tuple(o) for o in os] for t, os in v["rescue"].items()}
        _, want = _attractor(base, initial_world(base), goal + 300, mono=mono)
        _, got = _attractor(sc, initial_world(sc), goal + 300, plan, mono=mono)
        assert got == want, (key, got, want)                         # rescued: the base scenario's own population range


# ---------- encounter (mass action) and Foxes and Rats ----------

def test_encounter_fires_by_mass_action():
    sc = scenario_from_dict({
        "persistence": "inertia", "resources": ["rat", "fox"],
        "transforms": [{"name": "hunt", "inputs": {"fox": 1, "rat": 1}, "outputs": {"fox": 2}, "encounter": 100}],
        "locations": [{"id": "a", "resources": {"rat": 30, "fox": 20}}], "evaluation_order": ["a"]})
    w, rp = run_turn(initial_world(sc), sc)
    assert [(e.transform, e.count) for e in rp.events] == [("hunt", 6)]   # 30 x 20 / 100
    assert w.stock[0].tolist() == [24, 26]
    w2 = initial_world(sc); w2.stock[0] = [9, 10]                          # 90 / 100: they never meet
    _, rp = run_turn(w2, sc)
    assert rp.events == [] and rp.skipped == []                            # idle, not short
    w3 = initial_world(sc); w3.stock[0] = [50, 300]                        # 150 meetings, but only 50 rats
    _, rp = run_turn(w3, sc)
    assert rp.events[0].count == 50


def _fr(rat, fox):
    import json
    data = json.loads((DATA / "foxes-and-rats.json").read_text())
    data["locations"][1]["resources"] = {"rat": rat}
    data["locations"][2]["resources"] = {"fox": fox}
    return scenario_from_dict(data)


def _fr_cycle(sc, turns=600):
    w, seen, tot = initial_world(sc), {}, []
    for t in range(turns):
        k = w.stock.tobytes()
        if k in seen:
            return seen[k], t - seen[k], tot[seen[k]:]
        seen[k] = t
        tot.append(tuple(int(x) for x in w.stock.sum(axis=0)))
        w, _ = run_turn(w, sc)
    raise AssertionError("no cycle")


def test_foxes_and_rats_is_a_lotka_volterra_cycle():
    start, period, cyc = _fr_cycle(load_scenario(DATA / "foxes-and-rats.json"))
    assert (start, period) == (0, 44)
    rats, foxes = [c[0] for c in cyc], [c[1] for c in cyc]
    assert (min(rats), max(rats), min(foxes), max(foxes)) == (16, 518, 19, 587)
    lag = (foxes.index(max(foxes)) - rats.index(max(rats))) % period
    assert 0 < lag < period // 2                 # the foxes peak after the rats
    # one boom and one bust each per cycle
    ups = lambda xs: sum(1 for i in range(len(xs)) if xs[i] > xs[i - 1] and xs[i] >= xs[(i + 1) % len(xs)])
    assert ups(rats) == ups(foxes) == 1


def test_foxes_and_rats_reach_the_same_cycle_from_any_start():
    _, _, ref = _fr_cycle(load_scenario(DATA / "foxes-and-rats.json"))
    for rat, fox in [(5, 5), (500, 10), (10, 400), (1000, 1000), (0, 100)]:
        _, period, cyc = _fr_cycle(_fr(rat, fox))
        assert period == 44 and set(cyc) == set(ref)


# ---------- draw (finding a subject by chance) and MSS Lotka-Volterra ----------

def _hunt(rat, fox, cover, cards=3, seed=0):
    sc = scenario_from_dict({
        "persistence": "inertia", "resources": ["rat", "fox", "cover"],
        "transforms": [{"name": "hunt", "inputs": {"fox": 1, "rat": 2}, "outputs": {"fox": 2},
                        "repeat": True, "draw": {"cards": cards, "subject": "rat"}}],
        "locations": [{"id": "hold", "resources": {"rat": rat, "fox": fox, "cover": cover}}],
        "evaluation_order": ["hold"],
    })
    return run_turn(initial_world(sc, seed=seed), sc)


def test_draw_finds_the_subject_by_chance():
    # nothing but rats to draw (bar one fox in a million cards): the fox eats
    w, rep = _hunt(10**6, 1, 0)
    assert [e.count for e in rep.events] == [1] and int(w.stock[0, 1]) == 2
    # ten rats lost in a million cards of cover: nobody finds two, and that is idle, not short
    w, rep = _hunt(10, 10, 10**6)
    assert rep.events == [] and rep.skipped == [] and w.stock[0].tolist() == [10, 10, 10**6]
    # a fair deck: some foxes eat, not all; each success spends 2 rats and makes a kit
    w, rep = _hunt(100, 40, 100)
    n = rep.events[0].count
    assert 0 < n < 40 and w.stock[0].tolist() == [100 - 2 * n, 40 + n, 100]


def test_draw_is_seeded_and_replays():
    a = [_hunt(100, 40, 100, seed=s)[0].stock.tolist() for s in range(8)]
    assert a == [_hunt(100, 40, 100, seed=s)[0].stock.tolist() for s in range(8)]
    assert len({str(x) for x in a}) > 1                        # different seeds, different luck


def test_draw_must_name_an_input_and_enough_cards():
    import pytest
    base = {"resources": ["rat", "fox"], "locations": [{"id": "a"}], "evaluation_order": ["a"]}
    for draw in ({"cards": 3, "subject": "fox"}, {"cards": 1, "subject": "rat"}, {"cards": 3, "subject": "owl"}):
        with pytest.raises(ValueError):
            scenario_from_dict({**base, "transforms": [
                {"name": "hunt", "inputs": {"rat": 2}, "outputs": {"fox": 1}, "draw": draw}]})


def _mss(seed, cover=None, turns=1000):
    import json
    data = json.loads((DATA / "mss-lotka-volterra.json").read_text())
    if cover is not None:
        data["locations"][0]["resources"]["cover"] = cover
    sc = scenario_from_dict(data)
    w, hist = initial_world(sc, seed=seed), []
    for _ in range(turns):
        hist.append((int(w.stock[0, 0]), int(w.stock[0, 1])))
        w, _ = run_turn(w, sc)
    return hist


def test_mss_lotka_volterra_booms_and_busts_without_dying_out():
    for seed in range(6):
        h = _mss(seed)[100:]
        rats, foxes = [r for r, _ in h], [f for _, f in h]
        assert min(rats) >= 10 and min(foxes) >= 5               # nobody dies out...
        assert max(rats) >= 3 * min(rats) and max(foxes) >= 3 * min(foxes)  # ...but both swing hard


def test_mss_lotka_volterra_needs_its_cover():
    # foxes alone dilute the deck, but cannot set a scale: without cover the rats are hunted out
    for seed in range(4):
        assert min(r for r, _ in _mss(seed, cover=0, turns=300)) < 7   # too few left to breed
