import json
from pathlib import Path

import pytest

from server.turns import LocalStore, WriteOnceError, current_turn, new_game, process_turn, submit_orders

DATA = Path(__file__).resolve().parent.parent / "scenarios_data"


def test_turn_files_flow(tmp_path):
    store = LocalStore(tmp_path)
    data = json.loads((DATA / "turning-season.json").read_text())
    new_game(store, "g1", data, players=["a", "b"])
    assert current_turn(store, "g1") == 0
    submit_orders(store, "g1", "a", 0, [{"location": "habitat", "transform": "scrub"}])
    assert not process_turn(store, "g1")          # b has not submitted
    submit_orders(store, "g1", "b", 0, [])
    assert process_turn(store, "g1")
    assert current_turn(store, "g1") == 1
    st = store.read("g1/state/0001.json")
    assert st["stacks"]["habitat"][0] == "scrub"   # the collapsed nudge became the top row
    rep = store.read("g1/replay/0001/a.json")
    assert rep["orders"] == [{"location": "habitat", "transform": "scrub"}]
    with pytest.raises(WriteOnceError):
        submit_orders(store, "g1", "b", 1, [])
        submit_orders(store, "g1", "b", 1, [])


def test_bad_orders_rejected_before_write(tmp_path):
    store = LocalStore(tmp_path)
    new_game(store, "g", json.loads((DATA / "turning-season.json").read_text()))
    with pytest.raises(ValueError):   # farm holds only one nudge on turn 0
        submit_orders(store, "g", "p1", 0, [{"location": "farm", "transform": "harvest"}] * 2)
    assert not store.exists("g/orders/0000/p1.json")


def test_game_ends_when_population_reaches_zero(tmp_path):
    store = LocalStore(tmp_path)
    new_game(store, "g", {
        "resources": ["person", "food", "air"],
        "transforms": [{"name": "survival", "inputs": {"person": 1, "food": 1, "air": 1}, "outputs": {"person": 1}}],
        "locations": [{"id": "hab", "resources": {"person": 2, "food": 1, "air": 1}}],
        "evaluation_order": ["hab"],
    })
    from server.turns import ended
    for t in range(2):
        assert ended(store, "g") is None
        submit_orders(store, "g", "p1", t, [])
        process_turn(store, "g")
    assert ended(store, "g")["turn"] == 2
    with pytest.raises(ValueError):
        submit_orders(store, "g", "p1", 2, [])
