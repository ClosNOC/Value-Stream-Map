"""Aggregation of activity metrics over a work-flow graph.

Specification: docs/MetricDictionary.md section 3 (serial models, tag F) and
section 9 (parallel and branching models: this project's provisional rules,
tag X, labelled "graph-derived").

The graph is reduced by repeatedly merging series and parallel sections. A
model that cannot be reduced to a single section is not well nested and the
result is "not computable". For a serial model the reduction gives exactly the
sums and product of section 3.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import networkx as nx

from vsm.domain.model import Activity, EdgeType, ModelGraph, SplitMode

_SOURCE = "\x00source"
_SINK = "\x00sink"


@dataclass(frozen=True)
class Agg:
    """Aggregate of a section. Times are in minutes; None means incomplete."""

    lead: float | None
    work: float | None  # process time of all work performed
    critical: float | None  # process time along the longest-lead-time path
    quality: float | None  # %C&A as a ratio
    missing_lead: frozenset[str] = frozenset()
    missing_process: frozenset[str] = frozenset()
    missing_quality: frozenset[str] = frozenset()


_IDENTITY = Agg(0.0, 0.0, 0.0, 1.0)


def _add(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a + b


def _mul(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a * b


def _missing(a: Agg, b: Agg) -> dict[str, frozenset[str]]:
    return {
        "missing_lead": a.missing_lead | b.missing_lead,
        "missing_process": a.missing_process | b.missing_process,
        "missing_quality": a.missing_quality | b.missing_quality,
    }


def series(a: Agg, b: Agg) -> Agg:
    return Agg(_add(a.lead, b.lead), _add(a.work, b.work), _add(a.critical, b.critical),
               _mul(a.quality, b.quality), **_missing(a, b))


def parallel_all(a: Agg, b: Agg) -> Agg:
    """Both branches are performed: the longest branch sets the lead time."""
    if a.lead is None or b.lead is None:
        lead = critical = None
    elif a.lead > b.lead or (a.lead == b.lead and (a.critical or 0) >= (b.critical or 0)):
        lead, critical = a.lead, a.critical
    else:
        lead, critical = b.lead, b.critical
    return Agg(lead, _add(a.work, b.work), critical, _mul(a.quality, b.quality), **_missing(a, b))


def parallel_one_of(a: Agg, share_a: float, b: Agg, share_b: float) -> Agg:
    """One branch is taken: share-weighted averages."""
    total = share_a + share_b

    def avg(x: float | None, y: float | None) -> float | None:
        if x is None or y is None:
            return None
        return (share_a * x + share_b * y) / total if total > 0 else None

    return Agg(avg(a.lead, b.lead), avg(a.work, b.work), avg(a.critical, b.critical),
               avg(a.quality, b.quality), **_missing(a, b))


def _activity_id(node: str) -> str:
    return node.split(":", 1)[1]


@dataclass
class _E:
    u: str
    v: str
    agg: Agg
    share: float | None


@dataclass
class Reduction:
    agg: Agg | None
    serial: bool
    activity_ids: tuple[str, ...]
    rework_edge_ids: tuple[str, ...] = ()
    problem: str | None = None  # set when the result is not computable
    problem_entities: tuple[str, ...] = field(default_factory=tuple)


def work_graph(model: ModelGraph, scope: list[Activity]) -> tuple[nx.DiGraph, tuple[str, ...]]:
    """Work-flow graph between the activities of one scope, without rework edges."""
    ids = {a.id for a in scope}
    g = nx.DiGraph()
    g.add_nodes_from(a.id for a in scope)
    rework: list[str] = []
    for e in model.edges:
        if e.type is not EdgeType.WORK_FLOW or e.source not in ids or e.target not in ids:
            continue
        if e.is_rework:
            rework.append(e.id)
            continue
        g.add_edge(e.source, e.target, share=e.share, id=e.id)
    return g, tuple(rework)


def reduce_scope(
    model: ModelGraph, scope: list[Activity], leaves: dict[str, Agg]
) -> Reduction:
    """Reduce the work-flow graph of one scope to a single aggregate."""
    ids = tuple(a.id for a in scope)
    if not scope:
        return Reduction(None, True, ids, problem="there are no activities")
    g, rework = work_graph(model, scope)

    if not nx.is_directed_acyclic_graph(g):
        cycle = [u for u, _ in nx.find_cycle(g)]
        return Reduction(None, False, ids, rework,
                         "the work flow has a cycle with no rework edge", tuple(cycle))

    entries = [n for n in g.nodes if g.in_degree(n) == 0]
    serial = len(entries) == 1 and all(
        g.in_degree(n) <= 1 and g.out_degree(n) <= 1 for n in g.nodes
    )
    by_id = {a.id: a for a in scope}

    unset = [n for n in g.nodes if g.out_degree(n) > 1 and by_id[n].split_mode is None]
    if unset:
        return Reduction(None, False, ids, rework,
                         "an activity with several outgoing work flows has no split mode",
                         tuple(unset))

    def mode(node: str) -> SplitMode:
        if node == _SOURCE:
            return SplitMode.ALL
        return by_id[_activity_id(node)].split_mode or SplitMode.ALL

    edges: list[_E] = []
    for a in scope:
        edges.append(_E(f"in:{a.id}", f"out:{a.id}", leaves[a.id], None))
    for u, v, data in g.edges(data=True):
        edges.append(_E(f"out:{u}", f"in:{v}", _IDENTITY, data.get("share")))
    for n in g.nodes:
        if g.in_degree(n) == 0:
            edges.append(_E(_SOURCE, f"in:{n}", _IDENTITY, None))
        if g.out_degree(n) == 0:
            edges.append(_E(f"out:{n}", _SINK, _IDENTITY, None))

    # Adjacency maps keep the reduction linear in the size of the graph.
    outs: dict[str, list[_E]] = {}
    ins: dict[str, list[_E]] = {}
    for e in edges:
        outs.setdefault(e.u, []).append(e)
        ins.setdefault(e.v, []).append(e)

    def merge_parallel(u: str, v: str) -> str | None:
        """Merge all edges from u to v into one. Returns a problem, or None."""
        same = [e for e in outs.get(u, []) if e.v == v]
        if len(same) < 2:
            return None
        first = same[0]
        for e in same[1:]:
            if mode(u) is SplitMode.ONE_OF:
                if first.share is None or e.share is None:
                    return _activity_id(u)
                first.agg = parallel_one_of(first.agg, first.share, e.agg, e.share)
                first.share = first.share + e.share
            else:
                first.agg = parallel_all(first.agg, e.agg)
            outs[u].remove(e)
            ins[v].remove(e)
        return None

    pending = [n for n in ins if n != _SINK]
    while pending:
        node = pending.pop()
        if node in (_SOURCE, _SINK) or len(ins.get(node, ())) != 1 \
                or len(outs.get(node, ())) != 1:
            continue
        a, b = ins[node][0], outs[node][0]
        merged = _E(a.u, b.v, series(a.agg, b.agg), a.share)
        outs[a.u].remove(a)
        ins[b.v].remove(b)
        del ins[node], outs[node]
        outs[a.u].append(merged)
        ins[b.v].append(merged)
        problem = merge_parallel(a.u, b.v)
        if problem is not None:
            return Reduction(None, False, ids, rework, "a branch has no share", (problem,))
        pending.extend((a.u, b.v))

    edges = [e for group in outs.values() for e in group]
    if len(edges) == 1 and edges[0].u == _SOURCE and edges[0].v == _SINK:
        return Reduction(edges[0].agg, serial, ids, rework)
    left = sorted({_activity_id(n) for e in edges for n in (e.u, e.v) if n not in (_SOURCE, _SINK)})
    return Reduction(None, False, ids, rework,
                     "the work flow is not well nested (splits and joins overlap)", tuple(left))
