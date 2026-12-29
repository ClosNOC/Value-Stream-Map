"""What the whole would take if a step lost half of the time that can change (X; 8.11).

One calculation for every screen and for AI assistants, so that they never disagree.

Where items take different routes, a saving counts for the share of items that go that way:
the measure is the average over the routes (section 9). Otherwise it is the longest route.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property

import networkx as nx

from vsm.analytics.necessary import in_order, longest, necessary_times, step_minutes, without_each
from vsm.analytics.reduction import Agg, reduce_scope, work_graph
from vsm.analytics.results import Analysis
from vsm.analytics.targets import charter_question
from vsm.analytics.value import value_kept
from vsm.domain.model import Activity, Edge, EdgeType, ModelGraph, SplitMode
from vsm.domain.valuestream import CharterScope

CUT = 0.5  # the share of the open time taken away in the comparison
MOST = 40  # with routes, only the steps with the most open time are tried: each needs a full pass


@dataclass(frozen=True)
class Lever:
    activity_id: str
    open: float  # minutes that can change
    saved: float  # minutes off the measure when half of them go


class Whole:
    """The time from start to finish, and what it becomes when steps get shorter."""

    def __init__(self, model: ModelGraph, analysis: Analysis, scope: CharterScope | None) -> None:
        self.acts = model.activities_in_scope(None)
        times = step_minutes(model, analysis)
        self.known = {a.id: times.get(a.id, (None, None))[0] or 0.0 for a in self.acts}
        self.held = necessary_times(model, analysis)
        self.value = value_kept(model, analysis, self.held)
        g, _ = work_graph(model, self.acts)
        self.order = in_order(g) if nx.is_directed_acyclic_graph(g) else []
        self.route = longest(self.order, self.known)[1]
        self.small, self.head = _in_runs(model, self.acts, g)
        self.runs = [n for n in self.small.nodes if isinstance(n, Activity)]
        self.average = bool(self.order) and any(
            a.split_mode is SplitMode.ONE_OF and g.out_degree(a.id) > 1 for a in self.acts
        ) and self._averaged({}) is not None
        self.total = self.after({})
        # The charter may protect these: not offered until a person has answered.
        self.asks = {a.id: q for a in self.acts if a.id not in self.held
                     and (q := charter_question(a, scope))}

    def _averaged(self, cut: dict[str, float]) -> float | None:
        lead: dict[str, float] = {}
        for i, v in self.known.items():
            lead[self.head[i]] = lead.get(self.head[i], 0.0) + v - cut.get(i, 0.0)
        found = reduce_scope(self.small, self.runs,
                             {i: Agg(v, 0.0, 0.0, 1.0) for i, v in lead.items()})
        return found.agg.lead if found.agg else None

    def after(self, cut: dict[str, float]) -> float:
        if self.average:
            return self._averaged(cut) or 0.0
        return longest(self.order, {i: v - cut.get(i, 0.0) for i, v in self.known.items()})[0]

    def open_time(self, i: str) -> float:
        """What is left after the time that has to stay and the time that adds value."""
        return self.known[i] - (self.held[i].minutes if i in self.held else 0.0) \
            - self.value.get(i, 0.0)

    def halves(self, ids: Iterable[str]) -> dict[str, float]:
        return {i: CUT * self.open_time(i) for i in ids}

    @cached_property
    def _levers(self) -> list[Lever]:
        free = sorted(((self.open_time(i), i) for i in self.known if i not in self.asks), reverse=True)
        free = [(t, i) for t, i in free if t > 1e-9]
        if self.average:
            out = [Lever(i, t, self.total - self.after({i: CUT * t})) for t, i in free[:MOST]]
        else:
            others = without_each(self.order, self.known) if self.order else {}
            # A step beside the longest route cannot shorten the whole.
            out = [Lever(i, t, self.total - max(self.total - CUT * t, others[i])
                         if i in self.route else 0.0) for t, i in free]
        place = {a.id: n for n, a in enumerate(self.acts)}
        return sorted(out, key=lambda x: (-round(x.saved, 6), -round(x.open, 6), place[x.activity_id]))

    def levers(self) -> list[Lever]:
        """Best first. Steps that change nothing are included, with nothing saved."""
        return self._levers


def _in_runs(model: ModelGraph, acts: list[Activity],
             g: nx.DiGraph) -> tuple[ModelGraph, dict[str, str]]:
    """The same routes with each run of steps that simply follow one another as one step, and
    the step that stands for each. Times in a run add up, so the average is the same, and a
    long map is as quick to try as a short one."""
    by_id = {a.id: a for a in acts}
    head: dict[str, str] = {}
    last: dict[str, str] = {}
    order = nx.topological_sort(g) if nx.is_directed_acyclic_graph(g) else list(g.nodes)
    for n in order:
        before = list(g.predecessors(n))
        joined = len(before) == 1 and before[0] in head and g.out_degree(before[0]) == 1
        head[n] = head[before[0]] if joined else n
        last[head[n]] = n
    nodes = [by_id[h].model_copy(update={"split_mode": by_id[t].split_mode})
             for h, t in last.items()]
    edges = [Edge(id=f"r{k}", type=EdgeType.WORK_FLOW, source=head[u], target=head[v],
                  share=d.get("share"))
             for k, (u, v, d) in enumerate(g.edges(data=True)) if head[u] != head[v]]
    return ModelGraph.model_construct(nodes=nodes, edges=edges), head
