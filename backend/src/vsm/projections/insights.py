"""What a supply chain manager can do about the time (X; MetricDictionary sections 8.10-8.12).

- levers: what the whole would take if one step lost half of the time that is open to change.
- groups: the time on the longest route by team and by place.
- waits, capacity, evidence: where work queues, what is nearly full, what the numbers rest on.
- inside: the steps inside an activity over time, for one item and for several in a row.

Everything is calculated from recorded values. Nothing is simulated: no variation, no chance.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from vsm.analytics.levers import CUT, Whole
from vsm.analytics.necessary import (
    Necessary,
    in_order,
    inner_flow,
    longest,
    necessary_times,
    step_minutes,
)
from vsm.analytics.reduction import work_graph
from vsm.analytics.results import Analysis, ResultState, show_duration, show_percent
from vsm.domain.model import Activity, EdgeType, ModelGraph, SplitMode
from vsm.analytics.targets import wait_is_held
from vsm.domain.quantities import Calendar, TimeUnit, from_minutes
from vsm.domain.valuestream import CharterScope

RUNS = (1, 3, 5)  # items in a row in the picture of the steps inside
SOURCES = {"DirectObservation": "Observed directly", "SystemData": "From a system",
           "TeamEstimate": "Team estimate", "Assumption": "Assumed", "Derived": "Worked out from other values"}


def plain(minutes: float, cal: Calendar) -> str:
    """A duration in the unit a person would use for it."""
    unit = (TimeUnit.MINUTE if minutes < 120 else
            TimeUnit.HOUR if minutes < 3 * cal.minutes_per_day else TimeUnit.DAY)
    return show_duration(from_minutes(minutes, unit, cal), unit.value)


def alike(minutes: float, whole: float, cal: Calendar) -> str:
    """In the unit of the whole, so that a list can be compared; small amounts in their own."""
    unit = (TimeUnit.MINUTE if whole < 120 else
            TimeUnit.HOUR if whole < 3 * cal.minutes_per_day else TimeUnit.DAY)
    value = from_minutes(minutes, unit, cal)
    return show_duration(value, unit.value) if value >= 0.5 or not minutes else plain(minutes, cal)


def insights(model: ModelGraph, analysis: Analysis, scope: CharterScope | None = None,
             whole: Whole | None = None) -> dict[str, Any]:
    acts = model.activities_in_scope(None)
    times = step_minutes(model, analysis)
    held = necessary_times(model, analysis)
    inside = [_inside(model, a, times, held) for a in model.activities() if model.children_of(a.id)]
    waits = _waits(model, times, held)
    capacity = _capacity(model, analysis, scope)
    g, _ = work_graph(model, acts)
    lead = {a.id: times.get(a.id, (None, None))[0] for a in acts}
    known = {i: v or 0.0 for i, v in lead.items()}
    base: dict[str, Any] = {"inside": inside, "waits": waits, "capacity": capacity, "levers": [], "to_settle": [],
                            "groups": [], "evidence": [], "together": None, "total": None, "average": False,
                            "at_least": any(v is None for v in lead.values()),
                            "missing": sum(v is None for v in lead.values())}
    if not acts or not any(known.values()) or not nx.is_directed_acyclic_graph(g):
        return base
    cal = model.calendar
    order = in_order(g)
    total, route = longest(order, known)
    names = {a.id: a.name or a.id for a in acts}

    # Levers: half of the open time of one step, and what that does to the whole.
    whole = whole or Whole(model, analysis, scope)
    asks = {i: q for i, q in whole.asks.items() if known[i] and (whole.average or i in route)}
    base["to_settle"] = [{"activity_id": i, "name": names[i], "time": alike(known[i], total, cal),
                          "says": asks[i]} for i in sorted(asks, key=lambda i: -known[i])]
    base["average"] = whole.average
    base["total"] = plain(whole.total, cal)
    levers = whole.levers()
    best = [x for x in levers if x.saved > 1e-9]
    base["levers"] = [{
        "activity_id": x.activity_id, "name": names[x.activity_id],
        "open": alike(x.open, total, cal), "saves": alike(x.saved, total, cal),
        "saved_minutes": x.saved,
        "share_display": show_percent(x.saved / whole.total * 100.0),
        "after": plain(whole.total - x.saved, cal), "width": x.saved / best[0].saved * 100.0,
        # Less than the full half: another route takes over, or only some items go this way.
        "limited": x.saved < CUT * x.open - 1e-6,
    } for x in best]
    base["no_effect"] = [{"activity_id": x.activity_id, "name": names[x.activity_id]}
                         for x in levers if x.saved <= 1e-9]
    if len(best) > 1:
        after = whole.after(whole.halves(x.activity_id for x in best[:3]))
        base["together"] = {"count": len(best[:3]), "after": plain(after, cal),
                            "saves": plain(whole.total - after, cal),
                            "share_display": show_percent((whole.total - after) / whole.total * 100.0)}

    # Whose time it is, and where: only steps on the longest route, so that it adds up.
    functions = {f.id: f.name for f in model.functions}
    by_id = {a.id: a for a in acts}
    for title, key, blank in (("By team", lambda a: functions.get(a.function_id or ""), "No team recorded"),
                              ("By place", lambda a: a.location, "No place recorded")):
        sums: dict[str, list[float]] = {}
        for i in route:
            row = sums.setdefault(key(by_id[i]) or blank, [0.0, 0.0])
            row[0] += known[i]
            row[1] += held[i].minutes if i in held else 0.0
        if set(sums) == {blank}:
            continue
        ordered = sorted(sums.items(), key=lambda x: -x[1][0])
        base["groups"].append({"title": title, "rows": [{
            "name": n, "time": alike(t, total, cal), "share_display": show_percent(t / total * 100.0),
            "width": t / ordered[0][1][0] * 100.0, "fixed": f / t * 100.0 if t else 0.0,
            "fixed_display": alike(f, total, cal) if f else None,
        } for n, (t, f) in ordered if t > 0]})

    # What the total rests on.
    weight: dict[str, float] = {}
    for i in route:
        a = by_id[i]
        source = a.lead_time.provenance.source.value if a.lead_time else "Derived"
        if known[i]:
            weight[source] = weight.get(source, 0.0) + known[i]
    base["evidence"] = [{"source": s, "name": SOURCES.get(s, s), "width": t / total * 100.0,
                         "share_display": show_percent(t / total * 100.0)}
                        for s, t in sorted(weight.items(), key=lambda x: list(SOURCES).index(x[0]))]
    return base


def _waits(model: ModelGraph, times: dict[str, tuple[float | None, float | None]],
           held: dict[str, Necessary]) -> list[dict[str, Any]]:
    names = {n.id: n.name or n.id for n in model.nodes}
    found = sorted(((e.queue.wait_time.minutes(model.calendar), e) for e in model.edges
                    if e.type is EdgeType.WORK_FLOW and e.queue and e.queue.wait_time
                    and e.queue.wait_time.value > 0), key=lambda x: -x[0])
    return [{"edge_id": e.id, "from": names[e.source], "to": names[e.target],
             "time": show_duration(e.queue.wait_time.value, e.queue.wait_time.unit.value),
             "stays": wait_is_held(e, m, times, held),
             "width": m / found[0][0] * 100.0} for m, e in found[:6]]


def _count(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0")


def _need(model: ModelGraph, a: Activity, percent: float, scope: CharterScope | None) -> dict[str, Any]:
    """The load and the limit of a step in amounts, because a percentage hides how close the
    two are, and how the recorded range of the demand moves it (8.3)."""
    limit = a.throughput_limit
    need = percent / 100.0 * limit.quantity
    demand = (scope.demand_rate if scope else None) or model.title_block.demand_rate
    busy = need * demand.maximum / demand.quantity if demand and demand.quantity and demand.maximum \
        and demand.maximum > demand.quantity else None
    unit = limit.unit_of_work + ("" if limit.unit_of_work.endswith("s") else "s")
    every = f"a {limit.period.value}"
    most = max(need, busy or 0.0, limit.quantity)
    each = f"each {limit.period.value}"
    bars = [(f"Needed {each}", need), *([("On a busy day" if limit.period.value == "day" else "At its busiest", busy)] if busy else []),
            (f"Can take {each}", limit.quantity)]
    says = f"About {_count(need)} {unit} {every} need it, and it can take {_count(limit.quantity)}."
    if busy:
        says += f" At its busiest it is about {_count(busy)}."
    return {"says": says, "bars": [{"label": n, "amount": f"{_count(v)} {unit}", "width": v / most * 100.0}
                                   for n, v in bars]}


def _capacity(model: ModelGraph, analysis: Analysis, scope: CharterScope | None) -> list[dict[str, Any]]:
    names = {n.id: n.name or n.id for n in model.nodes}
    rows = [(m.value, m) for m in analysis.activity_metrics
            if m.id == "UTILIZATION" and m.state is ResultState.VALUE and m.value is not None]
    return [{"activity_id": m.scope_id, "name": names[m.scope_id], "display": m.display,
             "width": min(v, 100.0), "state": "over" if v >= 100 else "near" if v >= 85 else "room",
             **_need(model, model.node(m.scope_id), v, scope)}
            for v, m in sorted(rows, key=lambda x: -x[0])]


def _inside(model: ModelGraph, parent: Activity, times: dict[str, tuple[float | None, float | None]],
            held: dict[str, Necessary]) -> dict[str, Any]:
    """The steps inside one activity over time, as a flow shop: every item goes through the
    same steps, and a step works on one item at a time (section 8.12)."""
    kids = model.children_of(parent.id)
    cal = model.calendar
    g = inner_flow(model, kids)
    functions = {f.id: f.name for f in model.functions}
    # How long an item stays, and how long it keeps the step busy.
    stay: dict[str, float] = {}
    busy: dict[str, float] = {}
    missing = []
    for k in kids:
        lead, work = times.get(k.id, (None, None))
        if lead is None and work is None:
            missing.append(k)
        stay[k.id] = max(lead or 0.0, work or 0.0)
        busy[k.id] = work if work is not None else stay[k.id]
    looped = not nx.is_directed_acyclic_graph(g)
    order = [k.id for k in kids] if looped else list(nx.lexicographical_topological_sort(
        g, key={k.id: n for n, k in enumerate(kids)}.get))
    by_id = {k.id: k for k in kids}
    rows = [{"activity_id": i, "name": by_id[i].name or i, "team": functions.get(by_id[i].function_id or ""),
             "time": plain(stay[i], cal) if by_id[i] not in missing else None,
             "fixed": held[i].minutes / stay[i] * 100.0 if i in held and stay[i] else 0.0,
             "fixed_reason": held[i].reason if i in held else None,
             "has_fixed": i in held} for i in order]
    unit = next((k.unit_of_work for k in kids if k.unit_of_work), None) or parent.unit_of_work or "item"
    out: dict[str, Any] = {"activity_id": parent.id, "name": parent.name or parent.id, "steps": rows,
                           "unit": unit, "missing": len(missing), "runs": [], "pace": None,
                           "gap": None, "one": None, "reason": None,
                           "in_listed_order": len(kids) > 1 and not any(
                               e.type is EdgeType.WORK_FLOW and e.source in by_id and e.target in by_id
                               for e in model.edges)}
    if looped:
        out["reason"] = "These steps loop back on themselves, so they cannot be laid out over time."
        return out
    if any(k.split_mode is SplitMode.ONE_OF for k in kids):
        out["reason"] = "An item takes only one of several paths here, so there is no single order to lay out."
        return out
    if not any(stay.values()):
        out["reason"] = "No times are recorded on these steps yet."
        return out

    for n in RUNS:
        free = dict.fromkeys(order, 0.0)
        bars, finish = [], 0.0
        for item in range(n):
            end: dict[str, float] = {}
            for i in order:
                begin = max(max((end[p] for p in g.predecessors(i)), default=0.0), free[i])
                end[i] = begin + stay[i]
                free[i] = begin + busy[i]
                if stay[i]:
                    bars.append((i, item, begin, stay[i]))
            finish = max(finish, *end.values())
        out["runs"].append({"items": n, "total": plain(finish, cal), "bars": [
            {"activity_id": i, "item": item + 1, "start": b / finish * 100.0, "width": w / finish * 100.0}
            for i, item, b, w in bars]})
    one, _ = longest(in_order(g), stay)
    out["one"] = plain(one, cal)
    slowest = max(order, key=lambda i: busy[i])
    if len(kids) > 1 and busy[slowest] > 0 and not missing:
        out["pace"] = {"activity_id": slowest, "name": by_id[slowest].name or slowest,
                       "every": plain(busy[slowest], cal)}
    lead = times.get(parent.id, (None, None))[0]
    if lead is not None and lead > one + 1e-9 and not missing:
        out["gap"] = {"time": plain(lead - one, cal), "of": plain(lead, cal),
                      "share_display": show_percent((lead - one) / lead * 100.0)}
    return out
