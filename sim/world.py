"""Mutable per-turn world state.

WorldState is the only thing that changes over a game: the stock matrix, the
per-location transform priority (persistent policy set by orders), plus tick and
seed. Everything structural lives in the immutable Scenario.

Priority is an **ordered list of single-transform rows**, not a score. Each
location holds a stack `priority[l]` — a `list[int]` of transform indices, index
0 = top of stack, **repeats allowed** — evaluated top to bottom each turn (see
engine.py). A nudge (see orders.py) collapses into a row inserted at the top, so
quantity is expressed by how many rows a transform has and precedence by where
they sit. The stack is the persistent state: an inserted row stays until some
future removal reaches it (the MVP has only insert-at-top, so stacks grow and
older rows sediment downward — IMPLEMENTATION §3.3). The stack is deliberately
player-agnostic: who inserted a row never enters the evaluation.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .scenario import Scenario


@dataclass
class WorldState:
    tick: int
    seed: int
    stock: np.ndarray                    # (L, R) int
    priority: list                       # per location: list[int] of transform indices, top first (repeats allowed)

    def copy(self) -> "WorldState":
        return WorldState(
            tick=self.tick,
            seed=self.seed,
            stock=self.stock.copy(),
            priority=[rows[:] for rows in self.priority],
        )

    def order(self, loc: int) -> list[int]:
        """The row stack at `loc`: transform indices in evaluation order, top first."""
        return self.priority[loc]

    def insert_row(self, loc: int, t: int) -> None:
        """Insert transform `t` as a new row at the top of `loc`'s stack."""
        self.priority[loc].insert(0, t)


def initial_world(scenario: Scenario, seed: int = 0) -> WorldState:
    return WorldState(
        tick=0,
        seed=seed,
        stock=scenario.initial_stock.copy(),
        priority=([rows[:] for rows in scenario.initial_stacks]
                  if scenario.initial_stacks is not None
                  else [list(range(scenario.T)) for _ in range(scenario.L)]),
    )
