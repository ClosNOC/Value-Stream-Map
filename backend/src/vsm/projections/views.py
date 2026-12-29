"""Projections: view models computed from a model version and its results.

A projection holds no domain facts of its own and never changes the model.
The browser adds only view state (positions, collapsed groups, selection).

- conventional_map: the value stream map of Figures 1.2 and 1.4. Level 1 only.
- topology: every node and edge at every level.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from vsm.analytics.necessary import necessary_times
from vsm.analytics.reduction import work_graph
from vsm.analytics.targets import charter_question
from vsm.analytics.value import value_kept
from vsm.analytics.results import Analysis, show_count, show_duration, show_percent
from vsm.projections.insights import alike
from vsm.domain.model import Activity, Annotation, EdgeType, ModelGraph
from vsm.domain.quantities import Calendar, TimeUnit, from_minutes, to_minutes
from vsm.domain.valuestream import CharterScope


def _queue(e) -> dict[str, Any] | None:
    q = e.queue
    if q is None:
        return None
    return {
        "count": q.count,
        "unit_of_work": q.unit_of_work,
        "count_display": show_count(q.count, q.unit_of_work) if q.count is not None else None,
        "wait_display": show_duration(q.wait_time.value, q.wait_time.unit.value)
        if q.wait_time else None,
        "note": q.note,
    }


def _edge(e) -> dict[str, Any]:
    return {"id": e.id, "type": e.type.value, "source": e.source, "target": e.target,
            "share": e.share, "is_rework": e.is_rework,
            "medium": e.medium.value if e.medium else None, "queue": _queue(e), "note": e.note}


def conventional_map(graph: ModelGraph, analysis: Analysis,
                     scope: CharterScope | None = None) -> dict[str, Any]:
    level1 = graph.activities_in_scope(None)
    ids = {a.id for a in level1}
    g, _ = work_graph(graph, level1)
    order = {a.id: i for i, a in enumerate(level1)}
    if nx.is_directed_acyclic_graph(g):
        generations = [sorted(gen, key=order.get) for gen in nx.topological_generations(g)]
    else:
        generations = [[a.id] for a in level1]
    place = {aid: (col, row) for col, gen in enumerate(generations) for row, aid in enumerate(gen)}

    values = {v.activity_id: v for v in analysis.activity_values}
    functions = {f.id: f.name for f in graph.functions}
    names = {n.id: n.name for n in graph.nodes}
    per_activity: dict[str, dict[str, str | None]] = {}
    for m in analysis.activity_metrics:
        per_activity.setdefault(m.scope_id or "", {})[m.id] = m.display

    sequence = sorted(level1, key=lambda a: (place[a.id][0], place[a.id][1]))
    blocks = []
    for number, a in enumerate(sequence, start=2):  # the customer is numbered 1 [FIG 1.2]
        v = values[a.id]
        blocks.append({
            "id": a.id, "name": a.name, "number": a.sequence_number or number,
            "column": place[a.id][0], "row": place[a.id][1],
            "function": functions.get(a.function_id) if a.function_id
            else names.get(a.performed_by) if a.performed_by else None,
            "resource_count": a.resource_count,
            "lead_time": v.lead_time.display if v.lead_time else None,
            "process_time": v.process_time.display if v.process_time else None,
            "percent_complete_accurate": v.percent_complete_accurate.display
            if v.percent_complete_accurate else None,
            "rolled_up": v.rolled_up, "has_children": bool(graph.children_of(a.id)),
            "split_mode": a.split_mode.value if a.split_mode else None,
            "join_mode": a.join_mode.value if a.join_mode else None,
            "location": a.location, "unit_of_work": a.unit_of_work,
            "step_kind": a.step_kind.value,
            "non_process_time": per_activity.get(a.id, {}).get("NON_PROCESS_TIME"),
            "lead_time_share": per_activity.get(a.id, {}).get("LEAD_TIME_SHARE"),
        })

    visible = ids | {n.id for n in graph.nodes if not isinstance(n, Activity | Annotation)}
    flows = [_edge(e) for e in graph.edges
             if e.type is not EdgeType.CONTAINS and e.source in visible and e.target in visible]
    edge_ids = {f["id"] for f in flows}

    summary_source = analysis.source_metrics
    if analysis.structure == "graph":
        summary_source = [m for m in analysis.extension_metrics if m.graph_derived]

    title = graph.title_block
    return {
        "view": "conventional-map",
        "title_block": {
            "organization": title.organization, "value_stream_name": title.value_stream_name,
            "demand_rate": None if title.demand_rate is None else
            f"{title.demand_rate.quantity:g} {title.demand_rate.unit_of_work} / "
            f"{title.demand_rate.period.value}",
            "champion": title.champion,
            "mapping_date": title.mapping_date.isoformat() if title.mapping_date else None,
        },
        "columns": len(generations),
        "rows": max((len(gen) for gen in generations), default=0),
        "customers": [{"id": n.id, "name": n.name} for n in graph.nodes if n.type == "Customer"],
        "external_parties": [{"id": n.id, "name": n.name} for n in graph.nodes
                             if n.type == "ExternalParty"],
        "information_systems": [{"id": n.id, "name": n.name} for n in graph.nodes
                                if n.type == "InformationSystem"],
        "blocks": blocks,
        "flows": flows,
        "annotations": [{"id": n.id, "name": n.name, "kind": n.kind,
                         "targets": [t for t in n.targets if t in visible or t in edge_ids]}
                        for n in graph.nodes if isinstance(n, Annotation)],
        "timeline": [{"activity_id": b["id"], "column": b["column"], "row": b["row"],
                      "lead_time": b["lead_time"], "process_time": b["process_time"]}
                     for b in blocks],
        "summary": [{"id": m.id, "label": m.label, "state": m.state.value, "display": m.display,
                     "reason": m.reason, "tag": m.tag, "graph_derived": m.graph_derived}
                    for m in summary_source],
        "time_bar": time_bar(graph, analysis, level1, g),
        "time_story": time_story(graph, analysis, blocks, g, scope),
    }


def time_bar(graph: ModelGraph, analysis: Analysis, level1: list[Activity],
             g: nx.DiGraph) -> dict[str, Any]:
    """The drawn map's timeline, to scale (X; MetricDictionary section 8.8).

    One segment per level-1 activity on the longest route through the map, sized by its
    share of that route's elapsed time, with the part of it that is hands-on work.
    """
    cal = graph.calendar
    values = {v.activity_id: v for v in analysis.activity_values}
    by_id = {a.id: a for a in level1}

    def minutes(shown) -> float | None:
        return None if shown is None else to_minutes(shown.value, TimeUnit(shown.unit), cal)

    lead = {a.id: minutes(values[a.id].lead_time) for a in level1}
    work = {a.id: minutes(values[a.id].process_time) for a in level1}
    if not level1:
        return {"state": "empty", "reason": "The map has no steps yet.", "segments": []}
    missing = [a.name or a.id for a in level1 if lead[a.id] is None]
    if missing:
        return {"state": "incomplete", "segments": [],
                "reason": "The bar needs a lead time on every step. Missing on: "
                          + ", ".join(missing) + "."}
    if not nx.is_directed_acyclic_graph(g):
        return {"state": "notComputable", "segments": [],
                "reason": "The steps loop back on themselves, so there is no single route "
                          "to draw."}
    for node in g.nodes:
        g.nodes[node]["lead"] = lead.get(node) or 0.0
    # Longest route by elapsed time. Ties keep the order the steps were entered in.
    best: dict[str, tuple[float, list[str]]] = {}
    for node in nx.topological_sort(g):
        before = max((best[p] for p in g.predecessors(node)), key=lambda b: b[0],
                     default=(0.0, []))
        best[node] = (before[0] + g.nodes[node]["lead"], [*before[1], node])
    total, route = max(best.values(), key=lambda b: b[0])
    if total <= 0:
        return {"state": "incomplete", "segments": [],
                "reason": "Every lead time on the map is zero."}
    unit = TimeUnit(values[route[0]].lead_time.unit)
    for step in route:  # show the totals in the largest unit used on the route
        u = TimeUnit(values[step].lead_time.unit)
        if to_minutes(1, u, cal) > to_minutes(1, unit, cal):
            unit = u
    route_work = [work[s] for s in route]
    work_known = all(w is not None for w in route_work)
    work_total = sum(w for w in route_work if w is not None)
    segments = []
    for step in route:
        a, v = by_id[step], values[step]
        within = None
        if work[step] is not None and lead[step]:
            within = min(100.0, work[step] / lead[step] * 100.0)
        share = lead[step] / total * 100.0
        segments.append({
            "activity_id": step, "name": a.name, "step_kind": a.step_kind.value,
            "lead_time": v.lead_time.display,
            "process_time": v.process_time.display if v.process_time else None,
            "share": share, "share_display": show_percent(share),
            "work_within": within,
        })
    on_route = set(route)
    # With alternative routes the end-to-end lead time is an average over them (section 9),
    # so it is shorter than this route. Say so, or the two figures look like a mistake.
    versus = _versus_average(analysis, total, cal)
    return {
        "state": "value", "reason": None, "segments": segments,
        "whole_map": len(on_route) == len(level1),
        "alongside": [a.name for a in level1 if a.id not in on_route],
        "total": show_duration(from_minutes(total, unit, cal), unit.value),
        "total_minutes": total,
        "versus_end_to_end": versus,
        "work": show_duration(work_total, "min") if work_known else None,
        "waiting": show_duration(from_minutes(total - work_total, unit, cal), unit.value)
        if work_known else None,
        "work_share": show_percent(work_total / total * 100.0) if work_known else None,
    }


def _versus_average(analysis: Analysis, total: float, cal: Calendar) -> str | None:
    e2e = next((m for m in analysis.extension_metrics if m.id == "E2E_LT_GRAPH"), None)
    if e2e is None or e2e.value is None or e2e.unit is None:
        return None
    if total - to_minutes(e2e.value, TimeUnit(e2e.unit), cal) <= 1e-6 * total:
        return None
    return (f"The end-to-end lead time is {e2e.display} because not every item takes "
            "this route: it averages the routes by the share of items on each.")


def _fixed(n, minutes_here: float, names: dict[str, str], display: str) -> dict[str, Any]:
    return {"share": n.minutes / minutes_here * 100.0 if minutes_here else 0.0, "whole": n.whole,
            "display": display, "reason": n.reason, "inside": [names[i] for i in n.inside]}


# A step is drawn as a major or a notable part of the time from these shares up (X).
MAJOR_SHARE, NOTABLE_SHARE = 25.0, 10.0


def time_story(graph: ModelGraph, analysis: Analysis, blocks: list[dict[str, Any]],
               g: nx.DiGraph, scope: CharterScope | None) -> dict[str, Any]:
    """Where the time goes, step by step (X; MetricDictionary section 8.9).

    Unlike the time bar it does not wait for complete data: a step with no lead time is
    listed as missing, takes no room, and makes the total a lower bound.
    """
    if not blocks:
        return {"state": "empty", "rows": []}
    cal = graph.calendar
    values = {v.activity_id: v for v in analysis.activity_values}
    names = {b["id"]: b["name"] for b in blocks}

    def minutes(shown) -> float | None:
        return None if shown is None else to_minutes(shown.value, TimeUnit(shown.unit), cal)

    lead = {b["id"]: minutes(values[b["id"]].lead_time) for b in blocks}
    work = {b["id"]: minutes(values[b["id"]].process_time) for b in blocks}
    missing = [i for i, v in lead.items() if v is None]
    looped = not nx.is_directed_acyclic_graph(g)

    # When each step starts, if it starts as soon as everything before it is done.
    start: dict[str, float] = dict.fromkeys(lead, 0.0)
    came_from: dict[str, str | None] = dict.fromkeys(lead, None)
    end = {i: v or 0.0 for i, v in lead.items()}
    if not looped:
        for node in nx.topological_sort(g):
            for p in g.predecessors(node):
                if came_from[node] is None or end[p] > start[node]:
                    start[node], came_from[node] = end[p], p
            end[node] = start[node] + (lead[node] or 0.0)
    total = max(end.values())
    route: set[str] = set()
    if total > 0 and not looped:
        cur: str | None = max(end, key=lambda i: end[i])
        while cur is not None:
            route.add(cur)
            cur = came_from[cur]
    timed = sorted((i for i in route if lead[i]), key=lambda i: -(lead[i] or 0.0))
    rank = {i: n for n, i in enumerate(timed, start=1)}
    held = necessary_times(graph, analysis)
    kept = {i: held[i].minutes if i in held else 0.0 for i in lead}
    worth = value_kept(graph, analysis, held)
    asks = {i: charter_question(graph.node(i), scope) if i not in held else None for i in lead}
    # The step on the route with the most time that is open to change. A step the charter may
    # protect is not offered until a person has answered.
    gain = max((i for i in timed if not asks[i] and (lead[i] or 0.0) - kept[i] - worth.get(i, 0.0) > 1e-9),
               key=lambda i: (lead[i] or 0.0) - kept[i] - worth.get(i, 0.0), default=None)

    known = [i for i in lead if lead[i]]
    unit = TimeUnit.MINUTE
    for i in known:  # show the totals in the largest unit used
        u = TimeUnit(values[i].lead_time.unit)
        if to_minutes(1, u, cal) > to_minutes(1, unit, cal):
            unit = u

    def shown(m: float) -> str:
        return show_duration(from_minutes(m, unit, cal), unit.value)

    names_of = {n.id: n.name or n.id for n in graph.nodes}
    rows = []
    for b in blocks:
        i = b["id"]
        minutes_here = lead[i] or 0.0
        share = minutes_here / total * 100.0 if total > 0 else 0.0
        rows.append({
            "activity_id": i, "name": b["name"], "team": b["function"],
            "step_kind": b["step_kind"], "lead_time": b["lead_time"],
            "process_time": b["process_time"], "waiting": b["non_process_time"],
            "start": start[i] / total * 100.0 if total > 0 else 0.0, "width": share,
            "working": min(100.0, work[i] / minutes_here * 100.0)
            if work[i] is not None and minutes_here else None,
            "share_display": show_percent(share) if i in route and lead[i] is not None and not missing else None,
            "rank": rank.get(i), "other_route": total > 0 and not looped and i not in route
            and lead[i] is not None,
            "weight": "missing" if lead[i] is None else "major" if share >= MAJOR_SHARE
            else "notable" if share >= NOTABLE_SHARE else "minor",
            "gain": i == gain and bool(held),
            # Asked, not assumed: the charter may say that this time has to stay.
            "ask_fixed": asks[i],
            "fixed": _fixed(held[i], minutes_here, names_of, alike(held[i].minutes, total, cal)) if i in held else None,
        })

    whole = not missing and not looped
    worked = [work[i] for i in route]
    working = sum(w for w in worked if w is not None) if whole and None not in worked else None
    top = timed[:3]
    kept_total = sum(kept[i] for i in route)
    value_total = sum(worth.get(i, 0.0) for i in route if not asks[i])
    unsettled = sum(lead[i] or 0.0 for i in route if asks[i])
    return {
        "state": "unknown" if total <= 0 else "looped" if looped else "value", "rows": rows,
        "total": shown(total) if total > 0 and not looped else None,
        "at_least": bool(missing), "missing": len(missing),
        "biggest": {"activity_id": top[0], "name": names[top[0]],
                    "lead_time": values[top[0]].lead_time.display,
                    "share_display": show_percent(lead[top[0]] / total * 100.0)}
        if top else None,
        "fixed": shown(kept_total) if kept_total else None,
        "unsettled": shown(unsettled) if unsettled else None,
        "value": shown(value_total) if value_total else None,
        "open": shown(total - kept_total - unsettled - value_total) if (kept_total or unsettled or value_total) and whole else None,
        "gain": {"activity_id": gain, "name": names[gain],
                 "open": show_duration(from_minutes(lead[gain] - kept[gain] - worth.get(gain, 0.0),
                                                    TimeUnit(values[gain].lead_time.unit), cal),
                                       values[gain].lead_time.unit)}
        if gain is not None and (kept_total or unsettled or value_total) else None,
        "top_three_share": show_percent(sum(lead[i] for i in top) / total * 100.0)
        if len(timed) > 4 else None,
        "working": show_duration(working, "min") if working is not None else None,
        "waiting": shown(total - working) if working is not None else None,
        "versus_end_to_end": _versus_average(analysis, total, cal) if whole else None,
        "calendar_note": f"A day here is {cal.hours_per_day:g} working hours."
        if len({values[i].lead_time.unit for i in known} & {"day", "h", "min"}) > 1
        and unit is TimeUnit.DAY else None,
    }


def topology(graph: ModelGraph, analysis: Analysis) -> dict[str, Any]:
    values = {v.activity_id: v for v in analysis.activity_values}
    functions = {f.id: f.name for f in graph.functions}
    nodes = []
    for n in graph.nodes:
        item: dict[str, Any] = {"id": n.id, "type": n.type.value, "name": n.name,
                                "parent": graph.parent_of(n.id)}
        if isinstance(n, Activity):
            v = values[n.id]
            item.update({
                "level": n.level, "function": functions.get(n.function_id),
                "step_kind": n.step_kind.value,
                "lead_time": v.lead_time.display if v.lead_time else None,
                "process_time": v.process_time.display if v.process_time else None,
                "percent_complete_accurate": v.percent_complete_accurate.display
                if v.percent_complete_accurate else None,
                "has_children": bool(graph.children_of(n.id)), "rolled_up": v.rolled_up,
            })
        if isinstance(n, Annotation):
            item.update({"kind": n.kind, "targets": n.targets})
        nodes.append(item)
    return {"view": "topology", "nodes": nodes,
            "edges": [_edge(e) for e in graph.edges if e.type is not EdgeType.CONTAINS]}
