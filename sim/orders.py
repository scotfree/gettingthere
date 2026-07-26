"""Order vocabulary.

Everything the player does runs on **nudges**. A control terminal mints *blank*
(unspecified) nudges into a location's stock; the player's whole turn is walking
those blank nudges and, for each, optionally **specifying a transform** — which
*collapses* that blank nudge into a row inserted at the top of the location's
priority stack. That is the entire MVP order vocabulary: one verb, `CollapseNudge`.

A nudge is not a currency some separate order pays — the nudge *is* the unit of
agency. Consuming one *is* the collapse:
  - You can only insert as many rows as you hold blank nudges at that location.
  - A blank nudge you do not specify is simply not consumed, and — being an
    ordinary resource nothing re-emits — decays in the tick. Political capital is
    use-it-or-lose-it.
  - Pre-targeted nudges (from cultural resources) arrive already specified via a
    transform's `actions`; they insert rows with no player involved (see engine.py).

A scenario that never declares a `nudge` resource simply has no blank nudges to
collapse, so its stacks cannot be nudged by a player at all.
"""
from __future__ import annotations

from dataclasses import dataclass

from .scenario import Scenario
from .world import WorldState


NUDGE = "nudge"


@dataclass
class CollapseNudge:
    """Collapse one held blank nudge at a location into a top-of-stack row insertion.

    `transform` is the target named by the player. Costs exactly one `nudge` held
    at the location — the consumption *is* the collapse. Any declared transform is a
    legal target for now (a future per-scenario restriction is an open issue).
    """
    location_id: str
    transform: str

    def cost(self) -> int:
        return 1


def apply_orders(world: WorldState, scenario: Scenario, orders) -> None:
    """Mutate `world` in place: collapse each specified blank nudge into a row insertion.

    Validation is all-or-nothing across the whole batch — if the collapses at a
    location would spend more blank nudges than are held there, nothing is applied,
    so a rejected turn leaves no trace. Collapses are applied in submission order,
    each inserting its row at the top of the stack.
    """
    orders = list(orders)
    for order in orders:
        if not isinstance(order, CollapseNudge):
            raise TypeError(f"unknown order type: {type(order).__name__}")
        if order.location_id not in scenario.location_index:
            raise ValueError(f"unknown location '{order.location_id}'")
        if order.transform not in scenario.transform_names:
            raise ValueError(f"unknown transform '{order.transform}'")

    # Tally cost per location so the batch can be validated before anything mutates.
    nudge_r = scenario.resource_index.get(NUDGE)
    spend: dict[int, int] = {}
    for order in orders:
        loc = scenario.location_index[order.location_id]
        spend[loc] = spend.get(loc, 0) + order.cost()
    for loc, cost in spend.items():
        if nudge_r is None:
            raise ValueError(
                f"scenario '{scenario.name}' declares no '{NUDGE}' resource, so there are "
                "no blank nudges to collapse")
        held = int(world.stock[loc, nudge_r])
        if held < cost:
            lid = scenario.location_ids[loc]
            raise ValueError(
                f"location '{lid}' holds {held} {NUDGE}(s) but the order specifies {cost}")

    for order in orders:
        loc = scenario.location_index[order.location_id]
        world.stock[loc, nudge_r] -= 1
        world.insert_row(loc, scenario.transform_names.index(order.transform))
