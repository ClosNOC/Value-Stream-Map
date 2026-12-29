"""Where to look first: candidate targets in one value stream.

Tag X: none of this is from the reference. It is a deterministic reading of
what the engine has already calculated, grouped by kind of evidence. There is
no blended score: each target states the evidence it rests on, so an analyst
or an AI assistant can judge it.

A target is a place to investigate, not a conclusion. The largest delay may be
a mandatory step; where a charter boundary seems to apply, the target says so.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from vsm.analytics.necessary import Necessary, answered_no, necessary_times, step_minutes
from vsm.analytics.results import Analysis, ResultState, show_duration, show_percent
from vsm.analytics.value import value_kept
from vsm.domain.model import Activity, Edge, EdgeType, ModelGraph, RiskLevel
from vsm.domain.valuestream import CharterScope

# Order in which categories are presented: hard limits first, missing data last.
CATEGORIES = ("capacity", "risk", "delay", "quality", "queue", "data")
TITLES = {
    "capacity": "Capacity constraints",
    "risk": "High-risk activities",
    "delay": "Where the lead time goes",
    "quality": "Quality of hand-offs",
    "queue": "Waiting between activities",
    "data": "Missing data",
}


class Target(BaseModel):
    category: str
    title: str
    evidence: str
    entity_ids: list[str]
    magnitude: float  # for ordering within a category; not a score
    caution: str | None = None
    basis: str  # where the underlying metric or rule is specified
    tag: str = "X"


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.casefold()) if len(w) >= 4}


def charter_question(a: Activity, scope: CharterScope | None) -> str | None:
    """The charter's own words, when they suggest that a step's time has to stay and nobody
    has said yet whether it does (MetricDictionary section 8.10)."""
    if a.fixed_time is not None:
        return None
    note = boundary_note(a.name, scope)
    return note.split("“", 1)[1].rstrip("”") if note else None


def boundary_note(name: str, scope: CharterScope | None) -> str | None:
    """A charter boundary that seems to concern this activity, for a person to judge."""
    if scope is None:
        return None
    for b in scope.boundaries:
        if _words(name) & _words(b.statement):
            return f"A charter boundary may apply: “{b.statement}”"
    return None


def wait_is_held(e: Edge, minutes: float, times: dict[str, tuple[float | None, float | None]],
                 held: dict[str, Necessary]) -> bool:
    """Whether a wait on a line is time that has to stay: it can only be part of the time of
    the step before or after it, and nothing of that step's time can change. A wait longer
    than a step's whole time cannot be part of it (8.10)."""
    ends = [i for i in (e.source, e.target) if (times.get(i, (None, None))[0] or 0.0) >= minutes - 1e-9]
    return bool(ends) and all(i in held and held[i].whole for i in ends)


def stream_targets(model: ModelGraph, scope: CharterScope | None,
                   analysis: Analysis) -> list[Target]:
    names = {n.id: n.name or n.id for n in model.nodes}
    level1 = model.activities_in_scope(None)
    per: dict[str, dict[str, object]] = {}
    for m in analysis.activity_metrics:
        per.setdefault(m.scope_id or "", {})[m.id] = m
    out: list[Target] = []

    # Capacity: activities at or near their stated limit.
    for a in level1:
        m = per.get(a.id, {}).get("UTILIZATION")
        if m is None or m.state is not ResultState.VALUE or m.value < 85:
            continue
        over = m.value >= 100
        out.append(Target(
            category="capacity", magnitude=m.value, entity_ids=[a.id],
            title=f"{names[a.id]}: {'over' if over else 'near'} its stated capacity",
            evidence=f"Demand reaching it is {m.display} of the limit of "
                     f"{a.throughput_limit.quantity:g} {a.throughput_limit.unit_of_work} per "
                     f"{a.throughput_limit.period.value}.",
            caution=boundary_note(names[a.id], scope),
            basis="MetricDictionary.md section 8.3, 8.4"))

    # Risk: what the people who run it said can go wrong.
    for a in model.activities():
        if a.risk_level is RiskLevel.HIGH:
            control = f" Current control: {a.control}." if a.control else " No control is recorded."
            out.append(Target(
                category="risk", magnitude=1.0, entity_ids=[a.id],
                title=f"{names[a.id]}: high risk",
                evidence=(a.risk or "Marked high risk; no description recorded.").rstrip(".")
                + "." + control,
                caution=boundary_note(names[a.id], scope),
                basis="Activity risk level, as recorded"))

    held, times = necessary_times(model, analysis), step_minutes(model, analysis)
    value_time = value_kept(model, analysis, held)

    # Delay: the activities that hold most of the lead time that is open to change.
    def open_part(aid: str) -> float:
        lead = times[aid][0]
        kept = (held[aid].minutes if aid in held else 0.0) + value_time.get(aid, 0.0)
        return 1.0 - kept / lead if lead else 1.0

    shares = sorted(((m.value * open_part(aid), m.value, aid) for aid, ms in per.items()
                     if (m := ms.get("LEAD_TIME_SHARE")) is not None
                     and m.state is ResultState.VALUE), reverse=True)
    for open_share, value, aid in shares[:3]:
        if open_share < 20:
            break
        idle = per[aid].get("NON_PROCESS_TIME")
        waiting = (f" Of that, {idle.display} is time when no work is being done on it."
                   if idle is not None and idle.state is ResultState.VALUE and idle.value > 0
                   else "")
        out.append(Target(
            category="delay", magnitude=open_share, entity_ids=[aid],
            title=f"{names[aid]}: {show_percent(value)} of the lead time",
            evidence=f"This activity accounts for {show_percent(value)} of the end-to-end "
                     f"lead time.{waiting}"
                     + (f" {show_percent(value - open_share)} has to stay or adds value."
                        if value - open_share > 1e-9 else ""),
            caution=None if aid in held or answered_no(model.node(aid)) else boundary_note(names[aid], scope),
            basis="MetricDictionary.md section 8.2, 8.4"))

    # Quality: hand-offs that are often not usable as received.
    for v in analysis.activity_values:
        q = v.percent_complete_accurate
        if q is not None and q.value < 90 and model.node(v.activity_id).level == 1:
            out.append(Target(
                category="quality", magnitude=100 - q.value, entity_ids=[v.activity_id],
                title=f"{names[v.activity_id]}: %C&A of {q.display}",
                evidence=f"Work passed on from here is usable as received {q.display} of the "
                         "time; the rest is corrected, completed or clarified downstream.",
                basis="MetricDictionary.md section 2"))

    # Queues: the longest recorded waits at hand-offs.
    waits = []
    for e in model.edges:
        if e.type is EdgeType.WORK_FLOW and e.queue and e.queue.wait_time:
            waits.append((e.queue.wait_time.minutes(model.calendar), e))
    for minutes, e in sorted(waits, key=lambda x: -x[0])[:3]:
        if minutes < 60:
            break
        if wait_is_held(e, minutes, times, held):
            continue
        w = e.queue.wait_time
        count = (f" with {e.queue.count:g} {e.queue.unit_of_work or 'items'} waiting"
                 if e.queue.count is not None else "")
        out.append(Target(
            category="queue", magnitude=minutes, entity_ids=[e.id, e.source, e.target],
            title=f"{names.get(e.source, e.source)} → {names.get(e.target, e.target)}: "
                  f"wait of {show_duration(w.value, w.unit.value)}",
            evidence=f"Recorded wait at this hand-off: {show_duration(w.value, w.unit.value)}"
                     f"{count}.",
            caution=boundary_note(names.get(e.target, ""), scope)
            or boundary_note(names.get(e.source, ""), scope),
            basis="MetricDictionary.md section 2, Queue"))

    # Data: what cannot be analysed until it is recorded.
    gaps = {"lead time": [], "process time": [], "%C&A": []}
    for a in level1:
        for label, value in (("lead time", a.lead_time), ("process time", a.process_time),
                             ("%C&A", a.percent_complete_accurate)):
            if value is None and not model.children_of(a.id):
                gaps[label].append(a.id)
    for label, ids in gaps.items():
        if ids:
            out.append(Target(
                category="data", magnitude=len(ids), entity_ids=ids,
                title=f"{len(ids)} of {len(level1)} activities have no {label}",
                evidence=f"Without it the stream's summary metrics that depend on {label} are "
                         "incomplete, and these activities cannot be compared with the others.",
                basis="backend/src/vsm/analytics/checks.py"))
    assumed = [a.id for a in level1 if any(
        v is not None and v.provenance.source.value in ("Assumption", "Derived")
        for v in (a.lead_time, a.process_time))]
    if assumed:
        out.append(Target(
            category="data", magnitude=len(assumed) / 2, entity_ids=assumed,
            title=f"{len(assumed)} of {len(level1)} activities rest on assumed or derived times",
            evidence="Their lead or process times are recorded as assumptions or were derived "
                     "from other values, not observed. Conclusions drawn from them are provisional.",
            basis="backend/src/vsm/analytics/checks.py"))

    order = {c: i for i, c in enumerate(CATEGORIES)}
    return sorted(out, key=lambda t: (order[t.category], -t.magnitude))
