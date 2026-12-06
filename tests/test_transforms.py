"""Hand-worked mechanical cases for the universal-decay engine.

The engine fires **single-use rows**: a location's priority is an ordered stack of
transform rows, each firing at most once per turn. Quantity is expressed by
stacking rows, not by a batch count. Nudges collapse into a row inserted at the
top of the stack (see orders.py).
"""
import numpy as np
import pytest

from sim import initial_world, run_turn, scenario_from_dict, CollapseNudge


def _stock(world, scenario, location, resource):
    return int(world.stock[scenario.location_index[location], scenario.resource_index[resource]])


def test_unreemitted_resources_decay():
    # air_storage re-emits one air; nothing re-emits the plant, so it vanishes.
    scenario = scenario_from_dict({
        "resources": ["plant", "air"],
        "transforms": [{"name": "air_storage", "inputs": {"air": 1}, "outputs": {"air": 1}}],
        "locations": [{"id": "loc", "resources": {"plant": 5, "air": 1}, "destinations": []}],
        "evaluation_order": ["loc"],
    })
    world, _ = run_turn(initial_world(scenario), scenario)
    assert _stock(world, scenario, "loc", "air") == 1    # persisted by the one storage row
    assert _stock(world, scenario, "loc", "plant") == 0  # decayed


def test_single_use_row_fires_at_most_once():
    # growth doubles plant, but a single row fires once: 5 plant -> consume 1, emit 2.
    scenario = scenario_from_dict({
        "resources": ["plant", "energy"],
        "transforms": [{"name": "growth", "inputs": {"plant": 1, "energy": 1},
                        "outputs": {"plant": 2}}],
        "locations": [{"id": "loc", "resources": {"plant": 5, "energy": 5}, "destinations": []}],
        "evaluation_order": ["loc"],
    })
    world, replay = run_turn(initial_world(scenario), scenario)
    assert replay.events[0].count == 1               # one firing, never batched
    assert _stock(world, scenario, "loc", "plant") == 2   # emitted 2, the other 4 decayed


def test_no_same_turn_chaining():
    # photosynthesis makes energy into next_stock; a same-turn energy consumer can't see it.
    scenario = scenario_from_dict({
        "resources": ["plant", "energy", "food"],
        "transforms": [
            {"name": "photosynthesis", "inputs": {"plant": 1}, "outputs": {"plant": 1, "energy": 1}},
            {"name": "convert", "inputs": {"energy": 1}, "outputs": {"food": 1}},
        ],
        "locations": [{"id": "loc", "resources": {"plant": 3, "energy": 0}, "destinations": []}],
        "evaluation_order": ["loc"],
    })
    world, _ = run_turn(initial_world(scenario), scenario)
    assert _stock(world, scenario, "loc", "energy") == 1  # one photosynthesis firing
    assert _stock(world, scenario, "loc", "food") == 0    # convert saw no current energy -> no chaining


def test_population_declines_under_shortage():
    # THE payoff of universal decay + single-use: one survival row re-emits one
    # person; everyone else is not re-emitted and is gone next turn.
    scenario = scenario_from_dict({
        "resources": ["person", "food", "air"],
        "transforms": [
            {"name": "survival", "inputs": {"person": 1, "food": 1, "air": 1}, "outputs": {"person": 1}},
        ],
        "locations": [{"id": "hab", "resources": {"person": 5, "food": 5, "air": 5}, "destinations": []}],
        "evaluation_order": ["hab"],
    })
    world, _ = run_turn(initial_world(scenario), scenario)
    assert _stock(world, scenario, "hab", "person") == 1  # one survival row -> one survivor


def test_stacking_rows_recovers_quantity():
    # Quantity is expressed by stacking rows. Three survival rows can feed up to
    # three people; food is the binding constraint when it runs short.
    def survive(food):
        scenario = scenario_from_dict({
            "resources": ["person", "food", "air"],
            "transforms": [
                {"name": "survival", "inputs": {"person": 1, "food": 1, "air": 1},
                 "outputs": {"person": 1}},
            ],
            "locations": [{"id": "hab", "resources": {"person": 5, "food": food, "air": 5}}],
            "evaluation_order": ["hab"],
        })
        hab = scenario.location_index["hab"]
        world = initial_world(scenario)
        world.priority[hab] = [0, 0, 0]        # three survival rows
        world, _ = run_turn(world, scenario)
        return _stock(world, scenario, "hab", "person")

    assert survive(food=5) == 3   # all three rows fire
    assert survive(food=2) == 2   # only two rows can be fed


def test_work_transform_consumes_metabolism():
    # farming embeds eating: the worker consumes food+air, so working is not free survival.
    scenario = scenario_from_dict({
        "resources": ["person", "food", "air", "plant", "energy"],
        "transforms": [
            {"name": "farming",
             "inputs": {"person": 1, "food": 1, "air": 1, "plant": 1, "energy": 1},
             "outputs": {"person": 1, "food": 2}},
        ],
        "locations": [{"id": "hab",
                       "resources": {"person": 1, "food": 1, "air": 1, "plant": 1, "energy": 1},
                       "destinations": []}],
        "evaluation_order": ["hab"],
    })
    world, _ = run_turn(initial_world(scenario), scenario)
    assert _stock(world, scenario, "hab", "person") == 1  # fed and re-emitted
    assert _stock(world, scenario, "hab", "food") == 2    # ate 1, produced 2
    assert _stock(world, scenario, "hab", "air") == 0     # breathed it (consumed, not stored)


# --- priority stack + collapsing nudges -------------------------------------

def _nudgeable(nudge=2):
    # A pool that supports exactly ONE firing per turn, so stack order decides
    # whether growth or atmosphere claims it.
    return scenario_from_dict({
        "resources": ["plant", "energy", "air", "nudge"],
        "transforms": [
            {"name": "growth", "inputs": {"plant": 1, "energy": 1}, "outputs": {"plant": 2}},
            {"name": "atmosphere", "inputs": {"plant": 1, "energy": 1},
             "outputs": {"plant": 1, "air": 1}},
        ],
        "locations": [{"id": "green", "resources": {"plant": 1, "energy": 1, "nudge": nudge}}],
        "evaluation_order": ["green"],
    })


def test_stack_order_changes_outcome():
    scenario = _nudgeable()
    # growth is authored first (top); it claims the only plant+energy, so atmosphere
    # never fires and no air is made. Collapsing a nudge onto atmosphere lifts it above.
    growth_first, _ = run_turn(initial_world(scenario), scenario)
    atmo_first, _ = run_turn(initial_world(scenario), scenario,
                             orders=[CollapseNudge("green", "atmosphere")])
    assert _stock(growth_first, scenario, "green", "air") == 0
    assert _stock(atmo_first, scenario, "green", "air") == 1
    assert not np.array_equal(growth_first.stock, atmo_first.stock)


def test_inserted_row_persists_across_turns():
    scenario = scenario_from_dict({
        "resources": ["plant", "energy", "air", "nudge"],
        "transforms": [
            {"name": "growth", "inputs": {"plant": 1, "energy": 1}, "outputs": {"plant": 2}},
            {"name": "atmosphere", "inputs": {"plant": 1, "energy": 1},
             "outputs": {"plant": 1, "air": 1}},
        ],
        "locations": [{"id": "green", "resources": {"plant": 40, "energy": 40, "nudge": 1}}],
        "evaluation_order": ["green"],
    })
    green = scenario.location_index["green"]
    atmosphere = scenario.transform_names.index("atmosphere")
    world = initial_world(scenario)
    # Collapse once; the inserted row stays on top on later plain turns without
    # being re-inserted.
    world, _ = run_turn(world, scenario, orders=[CollapseNudge("green", "atmosphere")])
    assert world.order(green)[0] == atmosphere
    world, _ = run_turn(world, scenario)   # no order this turn
    assert world.order(green)[0] == atmosphere


def test_insertion_order_is_defined():
    # Insert-at-top is NOT commutative: two collapses in one turn give different
    # stacks depending on submission order (the last one submitted ends on top).
    scenario = scenario_from_dict({
        "resources": ["plant", "energy", "air", "nudge"],
        "transforms": [
            {"name": "growth", "inputs": {"plant": 1, "energy": 1}, "outputs": {"plant": 2}},
            {"name": "atmosphere", "inputs": {"plant": 1, "energy": 1},
             "outputs": {"plant": 1, "air": 1}},
        ],
        "locations": [{"id": "green", "resources": {"plant": 40, "energy": 40, "nudge": 2}}],
        "evaluation_order": ["green"],
    })
    green = scenario.location_index["green"]
    growth = scenario.transform_names.index("growth")
    atmosphere = scenario.transform_names.index("atmosphere")

    a = initial_world(scenario)
    a, _ = run_turn(a, scenario, orders=[CollapseNudge("green", "atmosphere"),
                                         CollapseNudge("green", "growth")])
    b = initial_world(scenario)
    b, _ = run_turn(b, scenario, orders=[CollapseNudge("green", "growth"),
                                         CollapseNudge("green", "atmosphere")])

    assert a.order(green) != b.order(green)      # arrival order matters
    assert a.order(green)[0] == growth           # last submitted lands on top
    assert b.order(green)[0] == atmosphere


def test_upstream_pool_and_downstream_migration():
    # habitat consumes greenhouse's plant across the edge; produced food lands in habitat.
    scenario = scenario_from_dict({
        "resources": ["person", "food", "plant"],
        "transforms": [
            {"name": "harvest", "inputs": {"person": 1, "plant": 1}, "outputs": {"person": 1, "food": 1}},
        ],
        "locations": [
            {"id": "greenhouse", "resources": {"plant": 5}, "destinations": ["habitat"]},
            {"id": "habitat", "resources": {"person": 2}, "destinations": []},
        ],
        "evaluation_order": ["habitat", "greenhouse"],
    })
    world, replay = run_turn(initial_world(scenario), scenario)
    assert replay.events[0].count == 1                         # single-use: one harvest firing
    assert _stock(world, scenario, "habitat", "food") == 1     # produced downstream
    assert _stock(world, scenario, "habitat", "person") == 1   # one worker re-emitted
    assert _stock(world, scenario, "greenhouse", "plant") == 0 # 1 consumed, 4 decayed


# --- tagged edges and input sets -------------------------------------------

def _wood_world(haul_input_set, storage=True):
    """forest <-> town as a symmetric road, tagged in opposite directions. One wood."""
    transforms = [{"name": "haul", "input_sets": [haul_input_set],
                   "inputs": {"wood": 1}, "outputs": {"wood": 1}}]
    if storage:
        transforms.append({"name": "store", "input_sets": ["local"],
                           "inputs": {"wood": 1}, "outputs": {"wood": 1}})
    return scenario_from_dict({
        "resources": ["wood"],
        "transforms": transforms,
        "locations": [
            {"id": "forest", "resources": {"wood": 1}},
            {"id": "town", "resources": {}},
        ],
        "edges": [
            {"from": "forest", "to": "town", "tags": ["cityward"]},
            {"from": "town", "to": "forest", "tags": ["forestward"]},
        ],
        "evaluation_order": ["town", "forest"],
    })


def test_directional_tag_moves_goods_one_hop_and_holds():
    # Pulling along `cityward` only: wood walks forest -> town, then local storage holds it.
    scenario = _wood_world("cityward")
    world = initial_world(scenario)

    world, _ = run_turn(world, scenario)
    assert _stock(world, scenario, "town", "wood") == 1
    assert _stock(world, scenario, "forest", "wood") == 0

    world, _ = run_turn(world, scenario)     # nothing upstream of town along cityward
    assert _stock(world, scenario, "town", "wood") == 1    # held by local storage
    assert _stock(world, scenario, "forest", "wood") == 0


def test_untagged_pull_flows_back_which_is_why_tags_exist():
    # The symmetric road is a 2-cycle, so topology alone carries no direction
    # (GDD §6). Same graph, same turn count, only the input set differs: pulling
    # on `nearby` lets the wood walk home again, pulling on `cityward` does not.
    # Storage is omitted deliberately so nothing pins the wood in place.
    def after_two_turns(tag):
        scenario = _wood_world(tag, storage=False)
        world = initial_world(scenario)
        for _ in range(2):
            world, _ = run_turn(world, scenario)
        return _stock(world, scenario, "forest", "wood")

    assert after_two_turns("nearby") == 1      # pulled straight back to the forest
    assert after_two_turns("cityward") == 0    # no back-edge carries the tag


def test_local_input_set_cannot_reach_upstream():
    scenario = scenario_from_dict({
        "resources": ["wood"],
        "transforms": [{"name": "hoard", "input_sets": ["local"],
                        "inputs": {"wood": 1}, "outputs": {"wood": 1}}],
        "locations": [
            {"id": "forest", "resources": {"wood": 1}, "destinations": ["town"]},
            {"id": "town", "resources": {}},
        ],
        "evaluation_order": ["town", "forest"],
    })
    world, _ = run_turn(initial_world(scenario), scenario)
    assert _stock(world, scenario, "town", "wood") == 0     # never saw the forest's stock
    assert _stock(world, scenario, "forest", "wood") == 1   # kept its own


def test_default_input_sets_reproduce_upstream_pool():
    # No input_sets and no edge tags: identical to the pre-tag behaviour.
    scenario = scenario_from_dict({
        "resources": ["person", "food", "plant"],
        "transforms": [{"name": "harvest", "inputs": {"person": 1, "plant": 1},
                        "outputs": {"person": 1, "food": 1}}],
        "locations": [
            {"id": "greenhouse", "resources": {"plant": 5}, "destinations": ["habitat"]},
            {"id": "habitat", "resources": {"person": 2}},
        ],
        "evaluation_order": ["habitat", "greenhouse"],
    })
    world, _ = run_turn(initial_world(scenario), scenario)
    assert _stock(world, scenario, "habitat", "food") == 1
    assert _stock(world, scenario, "greenhouse", "plant") == 0


# --- actions (pre-targeted nudges) ------------------------------------------

def _agitator_scenario():
    # Energy is scarce (1), so only the top rows fire. photosynthesis regenerates
    # energy for next turn. agitate inserts an atmosphere row for next turn.
    return scenario_from_dict({
        "resources": ["plant", "energy", "air", "zeal"],
        "transforms": [
            {"name": "growth", "inputs": {"plant": 1, "energy": 1}, "outputs": {"plant": 2}},
            {"name": "atmosphere", "inputs": {"plant": 1, "energy": 1},
             "outputs": {"plant": 1, "air": 1}},
            {"name": "photosynthesis", "inputs": {"plant": 1},
             "outputs": {"plant": 1, "energy": 1}},
            {"name": "agitate", "inputs": {"zeal": 1}, "outputs": {},
             "actions": [{"type": "priority_nudge", "transform": "atmosphere"}]},
        ],
        "locations": [{"id": "green", "resources": {"plant": 10, "energy": 1, "zeal": 2}}],
        "evaluation_order": ["green"],
    })


def test_action_inserts_row_only_from_next_turn():
    scenario = _agitator_scenario()
    green = scenario.location_index["green"]
    atmosphere = scenario.transform_names.index("atmosphere")

    world = initial_world(scenario)
    world, _ = run_turn(world, scenario)
    # growth is authored above atmosphere and claimed the only energy, so the row
    # agitate inserted this turn cannot have reordered the pass that emitted it.
    assert _stock(world, scenario, "green", "air") == 0
    # ...but it landed: an atmosphere row is now on top for next turn.
    assert world.order(green)[0] == atmosphere

    world, _ = run_turn(world, scenario)
    assert _stock(world, scenario, "green", "air") > 0


def test_action_targeting_unknown_transform_is_rejected():
    with pytest.raises(ValueError, match="unknown target transform"):
        scenario_from_dict({
            "resources": ["zeal"],
            "transforms": [{"name": "agitate", "inputs": {"zeal": 1}, "outputs": {},
                            "actions": [{"type": "priority_nudge", "transform": "nope"}]}],
            "locations": [{"id": "green", "resources": {"zeal": 1}}],
            "evaluation_order": ["green"],
        })


def test_action_delta_is_rejected():
    # actions no longer carry a delta; the loader rejects it with guidance.
    with pytest.raises(ValueError, match="no longer take a 'delta'"):
        scenario_from_dict({
            "resources": ["zeal"],
            "transforms": [{"name": "agitate", "inputs": {"zeal": 1}, "outputs": {},
                            "actions": [{"type": "priority_nudge",
                                         "transform": "agitate", "delta": 1}]}],
            "locations": [{"id": "green", "resources": {"zeal": 1}}],
            "evaluation_order": ["green"],
        })


# --- the nudge economy ------------------------------------------------------

def test_collapsing_a_nudge_is_paid_for_and_then_gone():
    scenario = _nudgeable(nudge=2)
    green = scenario.location_index["green"]
    atmosphere = scenario.transform_names.index("atmosphere")
    world, _ = run_turn(initial_world(scenario), scenario,
                        orders=[CollapseNudge("green", "atmosphere")])
    # one blank nudge consumed; nothing re-emits a nudge, so the rest decay too
    assert _stock(world, scenario, "green", "nudge") == 0
    assert world.order(green)[0] == atmosphere


def test_specifying_more_nudges_than_held_is_rejected_whole():
    scenario = _nudgeable(nudge=2)
    green = scenario.location_index["green"]
    world = initial_world(scenario)
    before = world.stock.copy()
    with pytest.raises(ValueError, match="specifies 3"):
        run_turn(world, scenario, orders=[CollapseNudge("green", "atmosphere"),
                                          CollapseNudge("green", "atmosphere"),
                                          CollapseNudge("green", "atmosphere")])
    assert np.array_equal(world.stock, before)     # caller's world untouched
    assert world.order(green) == [0, 1]            # stack unchanged (no partial insert)


def test_scenario_without_nudge_resource_cannot_be_nudged():
    scenario = scenario_from_dict({
        "resources": ["plant"],
        "transforms": [{"name": "hold", "inputs": {"plant": 1}, "outputs": {"plant": 1}}],
        "locations": [{"id": "green", "resources": {"plant": 1}}],
        "evaluation_order": ["green"],
    })
    with pytest.raises(ValueError, match="declares no 'nudge' resource"):
        run_turn(initial_world(scenario), scenario, orders=[CollapseNudge("green", "hold")])


def test_replay_records_skipped_rows_and_shortfall():
    scenario = scenario_from_dict({
        "resources": ["food", "energy"],
        "transforms": [{"name": "food_storage", "inputs": {"food": 1, "energy": 1}, "outputs": {"food": 1}}],
        "locations": [{"id": "loc", "resources": {"food": 3, "energy": 1},
                       "stack": [["food_storage", 2]]}],
        "evaluation_order": ["loc"],
    })
    _, replay = run_turn(initial_world(scenario), scenario)
    assert [e.row for e in replay.events] == [0]
    assert len(replay.skipped) == 1
    k = replay.skipped[0]
    assert (k.transform, k.row, k.short) == ("food_storage", 1, {"energy": (0, 1)})
