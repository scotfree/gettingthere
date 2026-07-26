"""Notebook-only visualization helpers.

Impure by design (matplotlib + networkx) and therefore kept OUT of sim/. These
read Scenario/WorldState but never mutate them.
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import networkx as nx


def _resource_summary(stock_row, resources) -> str:
    parts = [f"{resources[i]}:{int(v)}" for i, v in enumerate(stock_row) if v != 0]
    return ", ".join(parts) if parts else "(empty)"


def build_graph(scenario) -> nx.DiGraph:
    """Location graph, layered upstream->downstream where that is well defined.

    Once roads are symmetric edge pairs (each half carrying the opposite
    directional tag) the raw graph is cyclic and has no topological layering —
    that is the whole reason tags exist. Such graphs get no `layer` attribute and
    `draw_world` falls back to a circular layout.
    """
    G = nx.DiGraph()
    for lid in scenario.location_ids:
        G.add_node(lid)
    for i, dsts in enumerate(scenario.destinations):
        for d in dsts:
            G.add_edge(scenario.location_ids[i], scenario.location_ids[d])
    if nx.is_directed_acyclic_graph(G):
        for layer, generation in enumerate(nx.topological_generations(G)):
            for node in generation:
                G.nodes[node]["layer"] = layer
    return G


def _fired_summary(events, location_id) -> str:
    """The transforms that fired at `location_id`, in evaluation order.

    Repeated firings (multiple rows of the same transform) collapse to `name ×n`.
    A few per line so a busy location does not blow the node label into one long
    string.
    """
    counts: dict[str, int] = {}
    for e in events:
        if e.location_id == location_id:
            counts[e.transform] = counts.get(e.transform, 0) + e.count
    if not counts:
        return "(nothing fired)"
    parts = [f"{name} ×{n}" if n > 1 else name for name, n in counts.items()]
    return "\n".join(", ".join(parts[k:k + 3]) for k in range(0, len(parts), 3))


def _edge_flows(events, G) -> dict:
    """Edge -> label of the resources that actually crossed it this turn.

    Reads `FireEvent.imports` (source location, resource, amount drawn from a
    neighbour) and aggregates by edge, resource, and the consuming transform. A
    resource satisfied from local stock produces no import and so no edge label.
    """
    flows: dict = {}
    for e in events:
        for src, res, amt in getattr(e, "imports", ()):
            edge = (src, e.location_id)          # source -> consuming location
            per_edge = flows.setdefault(edge, {})
            key = (res, e.transform)
            per_edge[key] = per_edge.get(key, 0) + amt
    labels = {}
    for edge, per_edge in flows.items():
        if G.has_edge(*edge):
            labels[edge] = "\n".join(
                f"{res} ×{amt} → {tf}" for (res, tf), amt in per_edge.items())
    return labels


def draw_world(world, scenario, ax=None, title=None, replay=None):
    """Draw the location graph for one turn.

    If `replay` (a Replay, or any iterable of FireEvents) is given, each node also
    lists the transforms that fired there on that turn. Omit it for state-only.
    """
    G = build_graph(scenario)
    if all("layer" in d for _, d in G.nodes(data=True)):
        pos = nx.multipartite_layout(G, subset_key="layer")
    else:
        pos = nx.circular_layout(G)   # cyclic: no upstream/downstream to lay out by
    if ax is None:
        _, ax = plt.subplots(figsize=(8, 5))
    events = getattr(replay, "events", replay) if replay is not None else None
    labels = {}
    for i, lid in enumerate(scenario.location_ids):
        label = f"{lid}\n{_resource_summary(world.stock[i], scenario.resources)}"
        if events is not None:
            label += f"\n─── fired ───\n{_fired_summary(events, lid)}"
        labels[lid] = label
    nx.draw_networkx_edges(G, pos, ax=ax, arrows=True, arrowsize=22,
                           edge_color="#888", width=1.5, node_size=6000)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color="#cfe8ff",
                           node_size=6000, edgecolors="#4a90d9", linewidths=1.5)
    nx.draw_networkx_labels(G, pos, labels=labels, ax=ax, font_size=8)
    if events is not None:
        edge_labels = _edge_flows(events, G)
        if edge_labels:
            nx.draw_networkx_edge_labels(
                G, pos, edge_labels=edge_labels, ax=ax, font_size=7, rotate=False,
                bbox=dict(boxstyle="round", fc="#fff5e6", ec="#e0a94a", alpha=0.9))
    ax.set_title(title if title is not None else f"tick {world.tick}")
    ax.axis("off")
    return ax


def summarize(world, scenario) -> str:
    lines = [f"tick {world.tick}"]
    for i, lid in enumerate(scenario.location_ids):
        # the priority stack is an ordered list of single-transform rows, top first
        order = " > ".join(scenario.transform_names[t] for t in world.order(i))
        lines.append(f"  {lid}: {_resource_summary(world.stock[i], scenario.resources)}")
        lines.append(f"      priority: {order}")
    lines.append("  TOTALS: " + _resource_summary(world.stock.sum(axis=0), scenario.resources))
    return "\n".join(lines)
