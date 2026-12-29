"""Time that has to stay (X; MetricDictionary section 8.10).

Some time cannot be cut: a required inspection, a waiting period, a drying time. People record it
on a step, for all of its time or a part, with the reason. Nothing here guesses: a step that
only looks fixed is asked about, never assumed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import networkx as nx

from vsm.analytics.results import Analysis
from vsm.domain.model import Activity, EdgeType, ModelGraph
from vsm.domain.quantities import TimeUnit, to_minutes


@dataclass(frozen=True)
class Necessary:
    minutes: float
    whole: bool  # nothing of the step's lead time is left to change
    reason: str | None = None
    inside: list[str] = field(default_factory=list)  # the steps inside that it comes from


def answered_no(a: Activity) -> bool:
    return a.fixed_time is not None and a.fixed_time.time is not None and a.fixed_time.time.value == 0


def step_minutes(model: ModelGraph, analysis: Analysis) -> dict[str, tuple[float | None, float | None]]:
    """Lead and process time of every activity in minutes, as entered or rolled up."""
    cal = model.calendar
    return {v.activity_id: tuple(
        None if t is None else to_minutes(t.value, TimeUnit(t.unit), cal)
        for t in (v.lead_time, v.process_time)) for v in analysis.activity_values}


def inner_flow(model: ModelGraph, kids: list[Activity]) -> nx.DiGraph:
    """The work flow between the steps inside an activity, without rework."""
    ids = [k.id for k in kids]
    g = nx.DiGraph()
    g.add_nodes_from(ids)
    g.add_edges_from((e.source, e.target) for e in model.edges
                     if e.type is EdgeType.WORK_FLOW and not e.is_rework
                     and e.source in g and e.target in g)
    if len(ids) > 1 and g.number_of_edges() == 0:  # not connected yet: in the order listed
        g.add_edges_from(zip(ids, ids[1:], strict=False))
    return g


Order = list[tuple[str, list[str]]]


def in_order(g: nx.DiGraph) -> Order:
    """The steps of a graph without loops, each after the steps before it."""
    return [(n, list(g.predecessors(n))) for n in nx.topological_sort(g)]


def longest(order: Order, weight: dict[str, float]) -> tuple[float, list[str]]:
    """The longest way through, and the steps on it."""
    end: dict[str, float] = {}
    before: dict[str, str | None] = {}
    for n, previous in order:
        p = max(previous, key=end.__getitem__, default=None)
        before[n] = p
        end[n] = (end[p] if p is not None else 0.0) + weight.get(n, 0.0)
    if not end:
        return 0.0, []
    cur: str | None = max(end, key=lambda i: end[i])
    total, path = end[cur], []
    while cur is not None:
        path.append(cur)
        cur = before[cur]
    return total, path[::-1]


def without_each(order: Order, weight: dict[str, float]) -> dict[str, float]:
    """For every step, the longest way through that does not pass it.

    With the steps in order, such a way must jump over the step: along a flow from an
    earlier step to a later one, or by starting after it or ending before it.
    """
    at = {n: k for k, (n, _) in enumerate(order)}
    head: dict[str, float] = {}
    tail = {n: weight.get(n, 0.0) for n in at}
    ends = set(at)
    for n, previous in order:
        head[n] = weight.get(n, 0.0) + max((head[p] for p in previous), default=0.0)
        ends.difference_update(previous)
    jumps: list[tuple[int, int, float]] = []
    for n, previous in reversed(order):
        for p in previous:
            tail[p] = max(tail[p], weight.get(p, 0.0) + tail[n])
            jumps.append((at[p], at[n], head[p] + tail[n]))
        if not previous:
            jumps.append((-1, at[n], tail[n]))
        if n in ends:
            jumps.append((at[n], len(order), head[n]))
    best = [0.0] * len(order)
    for a, b, length in jumps:
        for k in range(a + 1, b):
            best[k] = max(best[k], length)
    return {n: best[k] for n, k in at.items()}


def necessary_times(model: ModelGraph, analysis: Analysis) -> dict[str, Necessary]:
    times = step_minutes(model, analysis)
    out: dict[str, Necessary] = {}

    def of(a: Activity) -> Necessary | None:
        lead, work = times.get(a.id, (None, None))
        # Without a lead time, the process time is the least the step takes.
        length = lead if lead is not None else work
        own = None
        if a.fixed_time is not None and not answered_no(a):
            stated = a.fixed_time.time
            wanted = stated.minutes(model.calendar) if stated else length or 0.0
            own = wanted if length is None else min(wanted, length)
        kids = model.children_of(a.id)
        inner = {k.id: found for k in kids if (found := of(k)) is not None}
        held, path = 0.0, []
        if inner and nx.is_directed_acyclic_graph(g := inner_flow(model, kids)):
            held, path = longest(in_order(g), {i: n.minutes for i, n in inner.items()})
            held = held if length is None else min(held, length)
        if own is None and not inner:
            return None
        source = [i for i in path if i in inner] if own is None or held > own else []
        minutes = max(own or 0.0, held)
        reason = a.fixed_time.reason if a.fixed_time and not source else None
        if source and not reason:
            reason = "; ".join(dict.fromkeys(r for i in source if (r := inner[i].reason))) or None
        out[a.id] = Necessary(
            minutes=minutes, reason=reason, inside=source,
            whole=(a.fixed_time is not None and a.fixed_time.time is None)
            or (length is not None and length > 0 and minutes >= length - 1e-9))
        return out[a.id]

    for a in model.activities_in_scope(None):
        of(a)
    return out
