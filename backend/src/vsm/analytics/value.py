"""Value-added time (X; MetricDictionary section 8.15).

A person says which steps add value for the customer. Hands-on time is not assumed to be value:
checking, driving and typing in again are work too (section 7).
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from vsm.analytics.necessary import Necessary, in_order, inner_flow, longest, step_minutes
from vsm.analytics.results import Analysis
from vsm.domain.model import Activity, ModelGraph


@dataclass(frozen=True)
class Value:
    minutes: float | None  # None: marked as value, but its hands-on time is not recorded
    complete: bool = True  # False: some of the steps inside are not judged yet


def value_times(model: ModelGraph, analysis: Analysis) -> dict[str, Value]:
    """For every step that is judged. A step not in the result still has to be asked about."""
    times = step_minutes(model, analysis)
    out: dict[str, Value] = {}

    def of(a: Activity) -> Value | None:
        lead, work = times.get(a.id, (None, None))
        kids = model.children_of(a.id)
        inner = {k.id: of(k) for k in kids}
        found: Value | None = None
        if a.value_time is not None:
            stated = a.value_time.time
            minutes = stated.minutes(model.calendar) if stated else work
            if minutes is not None and lead is not None:
                minutes = min(minutes, lead)
            found = Value(minutes)
        elif work == 0:  # nobody works on it, and nobody has said that it adds value
            found = Value(0.0)
        elif any(k.value_time is not None for k in kids) and nx.is_directed_acyclic_graph(
                g := inner_flow(model, kids)):
            known = {i: v.minutes for i, v in inner.items() if v and v.minutes is not None}
            total, _ = longest(in_order(g), known)
            found = Value(total if lead is None else min(total, lead),
                          all(v and v.minutes is not None and v.complete for v in inner.values()))
        if found:
            out[a.id] = found
        return found

    for a in model.activities_in_scope(None):
        of(a)
    return out


def value_kept(model: ModelGraph, analysis: Analysis, held: dict[str, Necessary]) -> dict[str, float]:
    """Minutes of each step that add value and are not already counted as having to stay.
    They are what the customer pays for, so nobody is told to cut them (8.10)."""
    times = step_minutes(model, analysis)
    out = {}
    for i, v in value_times(model, analysis).items():
        lead = times.get(i, (None, None))[0]
        if v.minutes and lead:
            out[i] = min(v.minutes, lead - (held[i].minutes if i in held else 0.0))
    return out
