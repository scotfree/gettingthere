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


def test_survive_goal_ends_the_game_on_arrival(tmp_path):
    from server.turns import ended
    store = LocalStore(tmp_path)
    new_game(store, "g", {
        "resources": ["person", "air"],
        "transforms": [{"name": "breathe", "inputs": {"person": 1, "air": 1}, "outputs": {"person": 1, "air": 1}}],
        "locations": [{"id": "hab", "resources": {"person": 2, "air": 2}, "stack": [["breathe", 2]]}],
        "evaluation_order": ["hab"],
        "goals": [{"type": "survive", "turns": 3}],
    })
    for t in range(3):
        assert ended(store, "g") is None
        submit_orders(store, "g", "p1", t, [])
        process_turn(store, "g")
    end = ended(store, "g")
    assert end["turn"] == 3 and end["outcome"] == "arrived" and "2 people" in end["reason"]
    with pytest.raises(ValueError):
        submit_orders(store, "g", "p1", 3, [])


def test_api_handle_round_trip(tmp_path):
    from server import api
    store = LocalStore(tmp_path)
    st, games = api.handle(store, DATA, "GET", "games")
    assert (st, games) == (200, [])
    st, out = api.handle(store, DATA, "POST", "games", {"scenario": "turning-season", "id": "g"})
    assert st == 200 and out == {"id": "g"}
    st, out = api.handle(store, DATA, "POST", "games/g/orders", {"turn": 0, "orders": []})
    assert out == {"processed": True, "turn": 1}
    st, g = api.handle(store, DATA, "GET", "games/g")
    assert g["turn"] == 1 and len(g["history"]) == 2
    assert api.handle(store, DATA, "GET", "games/g/turn/9")[0] == 404
    assert api.handle(store, DATA, "GET", "nope")[0] == 404
    import json as _j
    assert _j.loads(api.handle_json(store, DATA, "GET", "games/g/turn/1"))["status"] == 200


def test_api_restart_copies_the_games_own_scenario(tmp_path):
    from server import api
    store = LocalStore(tmp_path)
    api.handle(store, DATA, "POST", "games", {"scenario": "arky-type", "id": "arky-type-20260101-000000"})
    api.handle(store, DATA, "POST", "games/arky-type-20260101-000000/orders", {"turn": 0, "orders": []})
    st, out = api.handle(store, DATA, "POST", "games", {"from": "arky-type-20260101-000000", "id": "again"})
    assert st == 200 and out["id"] == "again"
    st, g = api.handle(store, DATA, "GET", "games/again")
    assert g["turn"] == 0 and g["scenario"]["name"] == "Arky Type"
    st, out = api.handle(store, DATA, "POST", "games", {"from": "arky-type-20260101-000000"})
    assert out["id"].startswith("arky-type-2") and out["id"] != "arky-type-20260101-000000"
    assert api.handle(store, DATA, "POST", "games", {"from": "nope"})[0] == 404
