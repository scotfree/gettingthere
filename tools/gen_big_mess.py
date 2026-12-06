"""Generate the "Big Mess" scenario: a 10x10 deck of rooms with a few bulkheads.

    python tools/gen_big_mess.py            # writes scenarios_data/big-mess.{json,svg}

Deterministic (fixed seed). Same small stock set as Arky Type: person, plant,
air, food, plus nudge. Every connection is a pair of untagged edges, so rows
that draw from `nearby` reach the four (or fewer) adjacent rooms. Rooms come in
four kinds:

  garden    plants grow, breathe out air, and are harvested by whoever lives there
  quarters  people eat, breed, and sit on a council that mints nudges
  corridor  carry food and air one room onward per turn (diffusion with delay)
  void      nothing: dead space that still blocks nothing

People only move by being drawn: a room's survival rows eat local people first,
then pull hungry neighbours in, so populations drift toward food. Nothing is
tuned to be stable; small garden/quarters clusters hold for a while and the
deck slides toward collapse unless nudged.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
N = 10
CELL = 100
SEED = 5

TRANSFORMS = [
    # garden
    {"name": "grow", "input_sets": ["local"], "inputs": {"plant": 1}, "outputs": {"plant": 2}},
    {"name": "photosynthesis", "input_sets": ["local"], "inputs": {"plant": 1}, "outputs": {"plant": 1, "air": 1}},
    {"name": "keep_plant", "input_sets": ["local"], "inputs": {"plant": 1}, "outputs": {"plant": 1}},
    {"name": "harvest", "input_sets": ["local"], "inputs": {"person": 1, "plant": 1}, "outputs": {"person": 1, "food": 5}},
    # people
    {"name": "birth", "input_sets": ["local", "nearby"], "inputs": {"person": 2, "food": 2, "air": 1}, "outputs": {"person": 3}},
    {"name": "council", "input_sets": ["local"], "inputs": {"person": 1, "food": 1, "air": 1}, "outputs": {"person": 1, "nudge": 1}},
    {"name": "survival", "input_sets": ["local", "nearby"], "inputs": {"person": 1, "food": 1, "air": 1}, "outputs": {"person": 1}},
    {"name": "pantry", "input_sets": ["local"], "inputs": {"food": 1}, "outputs": {"food": 1}},
    {"name": "keep_air", "input_sets": ["local", "nearby"], "inputs": {"air": 1}, "outputs": {"air": 1}},
    # corridors
    {"name": "carry_food", "input_sets": ["nearby"], "inputs": {"food": 1}, "outputs": {"food": 1}},
    {"name": "carry_air", "input_sets": ["nearby"], "inputs": {"air": 1}, "outputs": {"air": 1}},
]

STACKS = {
    # one grow row against two harvests: a garden mines its starting plants and slowly goes barren
    "garden": lambda r: [["harvest", 2], "council", ["survival", 2], "grow", ["photosynthesis", 3], ["keep_plant", 60], ["pantry", 3]],
    "quarters": lambda r: [["birth", 1], "council", ["survival", r.choice([3, 4])], ["pantry", r.choice([2, 3])],
                           ["keep_air", 2]],
    "corridor": lambda r: [["carry_food", 2], ["carry_air", 2]],
    "void": lambda r: [],
}


def cid(x: int, y: int) -> str:
    return f"{'ABCDEFGHIJ'[x]}{y + 1}"


def generate(seed: int = SEED, walls: float = 0.18, gardens: int = 14, quarters: int = 16, voids: int = 10):
    r = random.Random(seed)
    cells = [(x, y) for y in range(N) for x in range(N)]
    # adjacency, minus some bulkheads, keeping the deck connected
    pairs = [((x, y), (x + 1, y)) for x in range(N - 1) for y in range(N)] + \
            [((x, y), (x, y + 1)) for x in range(N) for y in range(N - 1)]
    r.shuffle(pairs)
    kept = set(pairs)
    for p in pairs[: int(len(pairs) * walls)]:
        kept.discard(p)
        if not _connected(cells, kept):
            kept.add(p)
    # room kinds: gardens scattered, quarters mostly beside gardens, a few voids
    kind = {c: "corridor" for c in cells}
    for c in r.sample(cells, gardens):
        kind[c] = "garden"
    nbrs = {c: [b for a, b in kept if a == c] + [a for a, b in kept if b == c] for c in cells}
    beside = [c for c in cells if kind[c] == "corridor" and any(kind[n] == "garden" for n in nbrs[c])]
    r.shuffle(beside)
    for c in beside[: quarters * 3 // 4]:
        kind[c] = "quarters"
    rest = [c for c in cells if kind[c] == "corridor"]
    r.shuffle(rest)
    for c in rest[: quarters - quarters * 3 // 4]:
        kind[c] = "quarters"
    rest = [c for c in cells if kind[c] == "corridor"]
    for c in r.sample(rest, voids):
        kind[c] = "void"

    locations = []
    for c in cells:
        k = kind[c]
        res = {}
        if k == "garden":
            res = {"plant": r.randint(20, 50), "person": r.choice([0, 1, 1, 2]), "nudge": 1}
        elif k == "quarters":
            res = {"person": r.randint(2, 5), "food": r.randint(2, 5), "air": r.randint(2, 4), "nudge": 1}
        res = {k2: v for k2, v in res.items() if v}
        locations.append({"id": cid(*c), "kind": k, "resources": res, "stack": STACKS[k](r),
                          "pos": [c[0] * CELL + CELL // 2, c[1] * CELL + CELL // 2]})
    edges = []
    for a, b in sorted(kept):
        edges.append({"from": cid(*a), "to": cid(*b)})
        edges.append({"from": cid(*b), "to": cid(*a)})
    order = [cid(*c) for c in cells]
    r.shuffle(order)
    return {
        "name": "Big Mess",
        "description": (
            "A 10x10 deck of rooms with bulkheads where some doors should be. Same stocks as Arky Type "
            "(person, plant, air, food, nudge). Gardens grow plants that breathe out air and are harvested "
            "by whoever lives in them; quarters feed, breed and mint nudges at a council; corridors pass food "
            "and air one room along per turn; voids are dead space. Hungry rooms pull people in from their "
            "neighbours, so the population drifts toward food, and quarters breed on their neighbours' "
            "harvest. Rooms are evaluated in a scrambled order. Nothing was tuned for balance: each garden "
            "starts with a big stand of plants that its two harvest rows mine faster than its one grow row "
            "replaces, so gardens go barren one by one and the deck slides toward collapse unless nudged "
            "(an extra grow row holds a garden level)."),
        "resources": ["person", "plant", "air", "food", "nudge"],
        "transforms": TRANSFORMS,
        "locations": locations,
        "edges": edges,
        "evaluation_order": order,
        "resource_info": {
            "person": "A crew member. Eats in the room they are in; a hungry room draws people in from next door.",
            "plant": "Each garden starts with a big stand. One grow row cannot keep up with two harvests, so gardens slowly go barren, and a garden with no plants never recovers.",
            "air": "Made only by garden plants. Corridors pass it along; quarters hold a little.",
            "food": "Harvested in gardens (5 per worker). Corridors pass it along; pantries keep a little.",
            "nudge": "Minted by each quarters' council, one a turn while it can eat. Spend it where it sits.",
        },
        "background": {"image": "big-mess.svg", "bounds": [0, 0, N * CELL, N * CELL]},
        "goals": [{"type": "survive", "turns": 100}],
    }, kept, kind


def _connected(cells, kept) -> bool:
    adj = {c: set() for c in cells}
    for a, b in kept:
        adj[a].add(b)
        adj[b].add(a)
    seen, todo = {cells[0]}, [cells[0]]
    while todo:
        for n in adj[todo.pop()]:
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return len(seen) == len(cells)


def svg(kept, kind) -> str:
    """Deck plating: a light grid, bulkheads drawn where neighbouring rooms have no door."""
    W = N * CELL
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {W}" font-family="Helvetica, Arial, sans-serif">',
         '<g fill="none" stroke="#8aa0b0" stroke-width="1">']
    for i in range(N + 1):
        s.append(f'<path d="M{i * CELL} 0 V{W} M0 {i * CELL} H{W}" stroke-opacity=".35"/>')
    # plate seams: a faint half-grid
    for i in range(N):
        h = i * CELL + CELL // 2
        s.append(f'<path d="M{h} 0 V{W} M0 {h} H{W}" stroke-opacity=".12" stroke-dasharray="2 6"/>')
    # rivets at every grid intersection
    for i in range(N + 1):
        for j in range(N + 1):
            s.append(f'<path d="M{i * CELL - 4} {j * CELL} h8 M{i * CELL} {j * CELL - 4} v8" stroke-opacity=".6"/>')
    # bulkheads: missing doors between adjacent rooms
    for x in range(N):
        for y in range(N):
            if x < N - 1 and ((x, y), (x + 1, y)) not in kept:
                X = (x + 1) * CELL
                s.append(f'<path d="M{X} {y * CELL + 12} V{(y + 1) * CELL - 12}" stroke="#c9d6df" stroke-width="5" stroke-opacity=".7"/>')
            if y < N - 1 and ((x, y), (x, y + 1)) not in kept:
                Y = (y + 1) * CELL
                s.append(f'<path d="M{x * CELL + 12} {Y} H{(x + 1) * CELL - 12}" stroke="#c9d6df" stroke-width="5" stroke-opacity=".7"/>')
    # void rooms: hatched
    for (x, y), k in kind.items():
        if k == "void":
            X, Y = x * CELL, y * CELL
            s.append(f'<path d="M{X + 20} {Y + 80} L{X + 80} {Y + 20} M{X + 20} {Y + 50} L{X + 50} {Y + 20} '
                     f'M{X + 50} {Y + 80} L{X + 80} {Y + 50}" stroke-opacity=".45"/>')
    s.append('</g><g fill="#8aa0b0" font-size="14" letter-spacing="2" fill-opacity=".8">')
    for i in range(N):
        s.append(f'<text x="{i * CELL + 8}" y="18">{"ABCDEFGHIJ"[i]}</text>')
        s.append(f'<text x="6" y="{i * CELL + CELL - 8}">{i + 1}</text>')
    s.append('</g><g font-size="13" letter-spacing="3"><rect x="808" y="962" width="6" height="26" fill="#e8401c"/>'
             '<text x="822" y="974" fill="#e8401c" font-weight="700">BIG MESS</text>'
             '<text x="822" y="988" fill="#8aa0b0" font-size="10">DECK 4 · PLATING</text></g></svg>')
    return "\n".join(s)


def main():
    data, kept, kind = generate()
    (ROOT / "scenarios_data/big-mess.json").write_text(json.dumps(data, indent=1) + "\n")
    (ROOT / "scenarios_data/big-mess.svg").write_text(svg(kept, kind) + "\n")
    print("wrote scenarios_data/big-mess.{json,svg}")


if __name__ == "__main__":
    main()
