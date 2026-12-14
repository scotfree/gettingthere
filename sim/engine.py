"""The tick engine: universal decay over a location DAG.

Turn semantics (implementation guide §3.3):
  - A turn is a double-buffer: inputs are drawn from this turn's stock (`current`,
    which depletes as transforms consume it); outputs are written to a fresh
    `next_stock` that starts empty. At the end, `next_stock` becomes the world.
  - PERSISTENCE. By default, UNIVERSAL DECAY: anything not re-emitted by some
    transform is gone next turn. A scenario may set `"persistence": "inertia"`
    instead: stock no row consumed carries over unchanged, so every change
    (eating, rotting, dying) is a transform, and nothing leaves except as some
    row's missing output.
    A resource persists only if a transform produces it — passive stockpiles do
    not exist; storage is itself a transform (e.g. `air -> air`, `food + energy
    -> food`). Population decline is emergent: a person no transform re-emits
    (because there was no food/air to run survival) simply is not in next_stock.
  - Because outputs land in the *next* buffer, there is no same-turn reuse or
    chaining: each token drives at most one transform per turn, and autocatalytic
    recipes cannot feed themselves (termination is trivial).
  - A transform marked `repeat` fires as many times as its pool allows from a
    single row (`eat` for everyone present, `starve` for whoever is left).
  - A transform with `encounter: N` fires by mass action: floor(product over its
    inputs of pool**need / N) times (within what the pool holds), so `fox + rat`
    meets as often as foxes x rats / N. Zero meetings is idle, not a shortage.
  - A transform with `draw: {cards: n, subject: r}` has to *find* its subject. Each
    attempt draws n cards, without replacement, from everything in its pool (one
    card per unit of stock, whatever the resource), and fires only if at least
    `need[r]` of them are r. Everything else in the pool (the hunters themselves,
    any cover) dilutes the deck. A `repeat` row makes one attempt per set of its
    other inputs (per fox), else one; failed attempts consume nothing and are
    idle, not short. Draws come from a hash of (seed, tick, location, row), so a
    turn still replays identically.
  - Locations are processed in evaluation_order; within a location, its priority
    stack top to bottom — the persistent per-location row list (`world.order(loc)`),
    each row firing at most once, so rows that earlier nudges inserted keep their
    effect. A location's pool = its own current stock + every upstream location's
    current stock. Consumption draws local stock first, then upstream in
    locations-list order; outputs land locally. Consuming upstream + producing
    locally is how resources migrate down the DAG.

Pure integer arithmetic; the only chance is `draw`, which is a pure function of
(seed, tick, location, row), so a turn replays identically.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .orders import apply_orders
from .scenario import Scenario
from .world import WorldState


@dataclass
class FireEvent:
    location_id: str
    transform: str
    count: int
    imports: list = field(default_factory=list)  # (source_location_id, resource, amount) drawn across an edge
    row: int = -1            # index in the location's stack (top = 0) of the row that fired


@dataclass
class SkipEvent:
    location_id: str
    transform: str
    row: int                 # index in the location's stack (top = 0)
    short: dict              # resource -> (held in pool when the row came up, needed)


@dataclass
class Replay:
    tick: int                # tick AFTER this turn
    events: list             # list[FireEvent], in evaluation order
    stock_after: np.ndarray
    stacks: list = field(default_factory=list)  # per location: the row stack this turn evaluated (after orders)
    skipped: list = field(default_factory=list)  # list[SkipEvent]: rows that came up but could not fire


def _pool(current: np.ndarray, rows: list[int]) -> np.ndarray:
    """Sum of the stock rows a transform may draw from (its input sets, precompiled)."""
    pool = np.zeros(current.shape[1], dtype=current.dtype)
    for row in rows:
        pool += current[row]
    return pool


def _consume(current: np.ndarray, rows: list[int], amount: np.ndarray, loc: int) -> list:
    """Remove `amount` per resource from the pool, draining `rows` in order.

    `rows` is local-first then upstream in locations-list order, so local stock
    goes before a neighbour's. The caller guarantees the pool holds at least
    `amount` (checked against it), so every resource is fully satisfied.

    Returns the *imports*: `(source_row, resource_index, amount)` triples for
    everything drawn from a row other than `loc` — i.e. what actually crossed an
    edge this firing. Draws satisfied from local stock produce no triple.
    """
    imports: list = []
    for r in range(amount.shape[0]):
        remaining = int(amount[r])
        if remaining == 0:
            continue
        for row in rows:
            if remaining == 0:
                break
            take = int(min(current[row, r], remaining))
            if take == 0:
                continue
            current[row, r] -= take
            remaining -= take
            if row != loc:
                imports.append((row, r, take))
    return imports


_M64 = (1 << 64) - 1
_GOLDEN = 0x9E3779B97F4A7C15


def _mix(x: int) -> int:
    """splitmix64's finalizer: a well-scrambled 64-bit hash of x."""
    x &= _M64
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & _M64
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & _M64
    return x ^ (x >> 31)


class _Draws:
    """A deterministic card stream for one row: splitmix64 keyed by (seed, tick, location, row).

    Plain integers, so another engine (a JS port) can reproduce it exactly.
    """

    def __init__(self, *key: int):
        s = 0
        for k in key:
            s = _mix(s ^ (int(k) & _M64) ^ _GOLDEN)
        self.state = s

    def below(self, n: int) -> int:
        self.state = (self.state + _GOLDEN) & _M64
        return _mix(self.state) % n


def _draw_firings(pool: np.ndarray, need_t: np.ndarray, mask: np.ndarray, cards: int, subject: int,
                  attempts: int, draws: _Draws) -> int:
    """How many of `attempts` find their subject. `pool` is a scratch copy, spent as firings succeed."""
    fired = 0
    for _ in range(attempts):
        if not np.all(pool[mask] >= need_t[mask]):
            break
        left, total, found = int(pool[subject]), int(pool.sum()), 0
        for _ in range(min(cards, total)):
            if draws.below(total) < left:
                found += 1
                left -= 1
            total -= 1
        if found >= need_t[subject]:
            pool -= need_t
            fired += 1
    return fired


def process_location(current: np.ndarray, next_stock: np.ndarray, order: list,
                     scenario: Scenario, loc: int, pending: list | None = None,
                     skipped: list | None = None, seed: int = 0, tick: int = 0) -> list:
    """Fire each row at most once, top to bottom. Consume from `current`, produce into `next_stock`.

    `order` is the location's row stack (transform indices, top first, repeats
    allowed). Each row is single-use: it fires once if the pool meets its every
    need, else not at all. A row of a `repeat` transform fires as many times as
    the pool allows (reported as one event with that count).

    `pending`, if given, collects `(location, target transform)` insertions for
    pre-targeted nudges emitted by the rows that fired. They are *not* applied
    here: nothing may mutate the stack this pass is reading (IMPLEMENTATION §3.3).

    `skipped`, if given, collects a SkipEvent for each row that could not fire,
    with what its pool held versus needed at the moment the row came up.
    """
    events: list = []
    for i, t in enumerate(order):
        need_t = scenario.need[t]
        emit_t = scenario.emit[t]
        mask = need_t > 0
        if not mask.any():
            continue  # no "something from nothing"
        rows = scenario.consume_rows[t][loc]
        pool = _pool(current, rows)
        # single-use: the row fires at most once, only if the pool meets every need
        if not np.all(pool[mask] >= need_t[mask]):
            if skipped is not None:
                short = {scenario.resources[r]: (int(pool[r]), int(need_t[r]))
                         for r in np.nonzero(mask & (pool < need_t))[0]}
                skipped.append(SkipEvent(scenario.location_ids[loc], scenario.transform_names[t], i, short))
            continue
        times = 1
        if scenario.repeat and scenario.repeat[t]:
            times = int(np.min(pool[mask] // need_t[mask]))
        if scenario.encounter and scenario.encounter[t]:
            # mass action: as many firings as the pools' product over the scale, within what they hold
            mass = 1
            for r in np.nonzero(mask)[0]:
                mass *= int(pool[r]) ** int(need_t[r])
            times = min(int(np.min(pool[mask] // need_t[mask])), mass // scenario.encounter[t])
            if times == 0:
                continue  # inputs on hand, but they did not meet: idle, not short
        if scenario.draw and scenario.draw[t]:
            cards, subject = scenario.draw[t]
            attempts = 1
            if scenario.repeat and scenario.repeat[t]:
                actors = mask.copy()
                actors[subject] = False
                by = actors if actors.any() else mask
                attempts = int(np.min(pool[by] // need_t[by]))
            times = _draw_firings(pool.copy(), need_t, mask, cards, subject, attempts,
                                  _Draws(seed, tick, loc, i))
            if times == 0:
                continue  # inputs on hand, but nobody found the subject: idle, not short
        imports_raw = _consume(current, rows, need_t * times, loc)
        next_stock[loc] += emit_t * times
        if pending is not None:
            for target in scenario.actions[t]:
                pending.extend([(loc, target)] * times)
        imports = [(scenario.location_ids[src], scenario.resources[ri], amt)
                   for src, ri, amt in imports_raw]
        events.append(FireEvent(scenario.location_ids[loc], scenario.transform_names[t], times, imports, row=i))
    return events


def run_turn(world: WorldState, scenario: Scenario, orders=(), seed: int | None = None):
    """(world, scenario, orders) -> (world', replay). Pure: the input world is not mutated."""
    new = world.copy()
    if seed is not None:
        new.seed = seed
    apply_orders(new, scenario, orders)

    # orders already applied, so `new.stock` reflects any nudges paid for this turn
    current = new.stock.copy()                # depletes as inputs are consumed
    next_stock = np.zeros_like(world.stock)   # built from outputs only -> everything else decays
    events: list = []
    pending: list = []                        # pre-targeted nudge insertions emitted this turn
    skipped: list = []                        # rows that could not fire, and why
    stacks = [rows[:] for rows in new.priority]  # the stacks this pass reads, for the replay
    for loc in scenario.evaluation_order:
        events.extend(process_location(current, next_stock, new.order(loc), scenario, loc, pending, skipped,
                                       seed=new.seed, tick=world.tick))

    # Applied only once the pass is over, so no location's stack changed under its
    # own evaluation. Insert-at-top is not commutative, so order matters: `pending`
    # is collected in a fixed order (evaluation_order x stack position x action
    # order), which keeps the result deterministic (IMPLEMENTATION §3.3).
    for loc, target in pending:
        new.insert_row(loc, target)

    if scenario.inertia:
        next_stock += current                 # whatever no row consumed stays where it is
    new.stock = next_stock
    new.tick += 1
    return new, Replay(tick=new.tick, events=events, stock_after=new.stock.copy(), stacks=stacks,
                       skipped=skipped)
