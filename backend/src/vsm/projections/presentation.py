"""The map as a short talk (X; MetricDictionary section 8.13).

The same results as the Time and Analysis tabs, in the words and round numbers a person would
say aloud. Nothing new is measured here. Every number and proportion the slides show is
worked out in this file; the front end only draws them.
"""

from __future__ import annotations

import re
from itertools import combinations, islice
from typing import Any

import networkx as nx

from vsm.analytics.levers import Whole
from vsm.analytics.necessary import in_order, inner_flow, longest, necessary_times, step_minutes
from vsm.analytics.reduction import work_graph
from vsm.analytics.results import Analysis, round_half_up, show_percent
from vsm.analytics.targets import charter_question
from vsm.analytics.value import Value, value_times
from vsm.domain.model import Activity, ExternalParty, ModelGraph, SplitMode
from vsm.domain.quantities import Calendar, TimeUnit, from_minutes, to_minutes
from vsm.domain.valuestream import CharterScope
from vsm.projections.insights import SOURCES

MOST_STOPS, OWN_STOP = 12, 8  # above 12 steps, neighbours outside the 8 longest are drawn together
MOST_ROUTES = 8  # more ways through than this are not told apart
NAMED = 3  # steps with their own colour in the hundred squares, and choices in "what if"
WORDS = {TimeUnit.MINUTE: "minute", TimeUnit.HOUR: "hour", TimeUnit.DAY: "day"}
LONG = {"m": TimeUnit.MINUTE, "h": TimeUnit.HOUR, "d": TimeUnit.DAY}
SMALLER = {TimeUnit.DAY: TimeUnit.HOUR, TimeUnit.HOUR: TimeUnit.MINUTE}


def say(minutes: float, unit: TimeUnit, cal: Calendar, about: bool = True) -> str:
    """A duration as said aloud: whole numbers from ten up, one decimal below, and "about"
    when that changed it. A smaller unit is used for less than one."""
    value = from_minutes(minutes, unit, cal)
    while value < 1 and unit in SMALLER:
        unit = SMALLER[unit]
        value = from_minutes(minutes, unit, cal)
    if 0 < value < 1:
        return "less than a minute"
    shown = round_half_up(value, 0 if value >= 10 else 1)
    text = format(shown.normalize(), "f")
    exact = abs(float(shown) - value) <= 5e-4 * value  # nobody says "about" for less
    word = WORDS[unit] + ("" if text == "1" else "s")
    return f"{'' if exact or not about else 'about '}{text} {word}"


def hundred(parts: list[float]) -> list[int]:
    """Whole squares out of a hundred that add up to a hundred: the largest remainders get
    the squares that rounding down leaves over."""
    total = sum(parts)
    if total <= 0:
        return [0 for _ in parts]
    exact = [p / total * 100.0 for p in parts]
    out = [int(e + 1e-9) for e in exact]
    for i in sorted(range(len(parts)), key=lambda i: out[i] - exact[i])[:100 - sum(out)]:
        out[i] += 1
    return out


def _parts(stays: float, asks: float, value: float, total: float, told) -> list[dict[str, Any]]:
    """The whole time: has to stay, still to settle, adds value, and can change."""
    return [{"kind": kind, "time": told(m), "share": m / total * 100.0}
            for kind, m in (("stays", stays), ("asks", asks), ("value", value),
                            ("open", total - stays - asks - value)) if m > 1e-9]


def _other_route(whole: Whole, g: nx.DiGraph, told) -> dict[str, Any] | None:
    """What the split above says about the items that do not take the longest route. Only when
    the routes can be told apart: each step passes its items one way, and there are few."""
    if not whole.average or any(g.out_degree(a.id) > 1 and a.split_mode is not SplitMode.ONE_OF
                                for a in whole.acts):
        return None
    ends = [n for n in g if g.out_degree(n) == 0]
    ways = list(islice((p for s in g if g.in_degree(s) == 0
                        for p in ([[s]] if s in ends else nx.all_simple_paths(g, s, ends))), MOST_ROUTES + 1))
    others = [p for p in ways if p != whole.route]
    if not others or len(ways) > MOST_ROUTES:
        return None
    way = max(others, key=lambda p: sum(whole.known[i] for i in p))
    share = 1.0
    for a, b in zip(way, way[1:], strict=False):
        share *= g.edges[a, b]["share"] if g.out_degree(a) > 1 else 1.0
    names = {a.id: a.name or "Unnamed step" for a in whole.acts}
    return {"names": [names[i] for i in way if i not in whole.route], "share": show_percent(share * 100.0),
            "total": told(sum(whole.known[i] for i in way)), "more": len(others) - 1,
            "open": told(sum(whole.open_time(i) for i in way if i not in whole.asks))}


def _value(model: ModelGraph, analysis: Analysis, worth: dict[str, Value]) -> dict[str, Any] | None:
    """Value-added time building up along the longest route (X; 8.15)."""
    acts = model.activities_in_scope(None)
    g, _ = work_graph(model, acts)
    if not acts or not nx.is_directed_acyclic_graph(g):
        return None
    times = step_minutes(model, analysis)
    lead = {a.id: times.get(a.id, (None, None))[0] for a in acts}
    known = {i: v or 0.0 for i, v in lead.items()}
    total, route = longest(in_order(g), known)
    if total <= 0:
        return None
    cal, names = model.calendar, {a.id: a.name or "Unnamed step" for a in acts}
    unit = TimeUnit.DAY if total >= 3 * cal.minutes_per_day else TimeUnit.HOUR
    steps, at, so_far = [], 0.0, 0.0
    for i in route:
        minutes = worth[i].minutes if i in worth else None
        so_far += minutes or 0.0
        steps.append({"activity_id": i, "name": names[i], "start": at / total * 100.0,
                      "width": known[i] / total * 100.0,
                      "value_width": (minutes or 0.0) / total * 100.0,
                      "adds": say(minutes, unit, cal) if minutes else None,
                      "so_far": say(so_far, unit, cal) if minutes else None, "level": so_far})
        at += known[i]
    for s in steps:  # how high the staircase stands after the step
        s["level"] = s["level"] / so_far * 100.0 if so_far else 0.0
    asks = [i for i in route if i not in worth]
    unknown = [names[i] for i in route if i in worth and worth[i].minutes is None]
    partly = [names[i] for i in route if i in worth and not worth[i].complete]
    complete = not (asks or unknown or partly) and all(lead[i] is not None for i in route)
    return {"steps": steps, "asks": [{"activity_id": i, "name": names[i]} for i in asks],
            "unknown": unknown, "partly": partly, "complete": complete, "none": so_far == 0,
            "judged": any(a.value_time is not None for a in model.activities()),
            "total": say(so_far, unit, cal), "whole": say(total, unit, cal),
            "share_display": show_percent(so_far / total * 100.0) if complete else None}


def _to_check(acts: list[Activity], times: dict[str, tuple[float | None, float | None]],
              scope: CharterScope | None, cal: Calendar) -> list[dict[str, Any]]:
    """Steps answered "all of it has to stay" because of a charter sentence that does not say
    how long. Often only a part is mandatory, so the answer is checked once (8.10)."""
    said = {b.statement for b in scope.boundaries} if scope else set()
    out = []
    for a in acts:
        lead = times.get(a.id, (None, None))[0]
        f = a.fixed_time
        if f is None or f.time is not None or not lead or f.reason not in said:
            continue
        stated = [to_minutes(float(n), LONG[u[0]], cal)
                  for n, u in re.findall(r"(\d+(?:\.\d+)?)[\s-]*(min|h|day)", f.reason.casefold())]
        if any(abs(m - lead) <= 0.01 * lead for m in stated):
            continue
        unit = TimeUnit.HOUR if lead < 3 * cal.minutes_per_day else TimeUnit.DAY
        out.append({"activity_id": a.id, "name": a.name or "Unnamed step", "time": say(lead, unit, cal),
                    "minutes": lead, "reason": f.reason,
                    "note": a.lead_time.provenance.note if a.lead_time else None})
    return sorted(out, key=lambda x: -x["minutes"])


def overview(model: ModelGraph, analysis: Analysis, scope: CharterScope | None = None,
             talk: dict[str, Any] | None = None) -> dict[str, Any]:
    """The whole map as one picture, with the steps inside a step one level down (X; 8.14)."""
    cal = model.calendar
    times = step_minutes(model, analysis)
    held = necessary_times(model, analysis)
    talk = talk or presentation(model, analysis, scope)
    best = talk["what_if"]["options"][0]["activity_id"] if talk.get("what_if") else None
    levels: dict[str, Any] = {}
    worth = value_times(model, analysis)

    def level(key: str, acts: list[Activity], g: nx.DiGraph) -> None:
        looped = not nx.is_directed_acyclic_graph(g)
        stay: dict[str, float | None] = {}
        for a in acts:
            lead, work = times.get(a.id, (None, None))
            stay[a.id] = lead if not key or work is None else max(lead or 0.0, work)
        known = {i: v or 0.0 for i, v in stay.items()}
        total, route = (0.0, []) if looped else longest(in_order(g), known)
        most = max(known.values(), default=0.0)
        listed = {a.id: n for n, a in enumerate(acts)}
        columns = [[a.id] for a in acts] if looped else [
            sorted(c, key=lambda i: (i not in route, listed[i])) for c in nx.topological_generations(g)]
        unit = TimeUnit.DAY if total >= 3 * cal.minutes_per_day else TimeUnit.HOUR
        by_id = {a.id: a for a in acts}
        steps = []
        for column, ids in enumerate(columns):
            for row, i in enumerate(ids):
                a, h = by_id[i], held.get(i)
                state = ("stays" if h.whole else "part") if h and h.minutes > 0 else (
                    "asks" if h is None and charter_question(a, scope) else "open")
                steps.append({
                    "activity_id": i, "name": a.name or "Unnamed step", "kind": a.step_kind.value,
                    "time": None if stay[i] is None else say(known[i], unit, cal),
                    "size": known[i] / most * 100.0 if most else 0.0, "column": column, "row": row,
                    "state": state, "stays": say(h.minutes, unit, cal) if state == "part" else None,
                    "why": h.reason if h else charter_question(a, scope),
                    "main": looped or i in route, "best": i == best,
                    "adds": say(worth[i].minutes, unit, cal) if i in worth and worth[i].minutes else None,
                    "inside": len(model.children_of(i))})
        missing = sum(1 for v in stay.values() if v is None)
        lead = times.get(key, (None, None))[0] if key else None
        levels[key] = {
            "steps": steps, "links": [[s, t] for s, t in g.edges], "columns": len(columns), "looped": looped,
            "missing": missing, "total": say(total, unit, cal) if total else None,
            # What the recorded time of the step holds beyond the steps inside it.
            "gap": say(lead - total, unit, cal) if lead and total and not missing and lead > total + 1e-9 else None,
            "whole": say(lead, unit, cal) if lead else None}
        for a in acts:
            if kids := model.children_of(a.id):
                level(a.id, kids, inner_flow(model, kids))

    top = model.activities_in_scope(None)
    level("", top, work_graph(model, top)[0])
    first = {s["activity_id"] for s in levels[""]["steps"] if s["column"] == 0}
    outside = [n.name for n in model.nodes if isinstance(n, ExternalParty)
               and any(e.source == n.id and e.target in first for e in model.edges)]
    return {"levels": levels, "value": _value(model, analysis, worth), "from": outside[0] if outside else None,
            "to": next((n.name for n in model.nodes if n.type == "Customer" and n.name), None),
            "total": talk.get("total"), "at_least": talk.get("at_least", False),
            "parts": talk.get("parts", []), "other_route": talk.get("other_route"),
            "average": bool(best and talk["what_if"]["average"]),
            "check": _to_check(top, times, scope, cal), "best": talk["what_if"]["options"][0] if best else None}


def presentation(model: ModelGraph, analysis: Analysis, scope: CharterScope | None = None,
                 whole: Whole | None = None) -> dict[str, Any]:
    acts = model.activities_in_scope(None)
    if not acts:
        return {"state": "empty"}
    g, _ = work_graph(model, acts)
    if not nx.is_directed_acyclic_graph(g):
        return {"state": "looped"}
    cal = model.calendar
    times = step_minutes(model, analysis)
    lead = {a.id: times.get(a.id, (None, None))[0] for a in acts}
    known = {i: v or 0.0 for i, v in lead.items()}
    order = in_order(g)
    total, route = longest(order, known)
    if total <= 0:
        return {"state": "unknown"}

    by_id = {a.id: a for a in acts}
    names = {a.id: a.name or "Unnamed step" for a in acts}
    missing = [names[i] for i, v in lead.items() if v is None]
    held = necessary_times(model, analysis)
    kept = {i: held[i].minutes if i in held else 0.0 for i in lead}
    ask = {i: charter_question(by_id[i], scope) if i not in held else None for i in lead}
    used = [TimeUnit(v.lead_time.unit) for v in analysis.activity_values
            if v.activity_id in lead and v.lead_time and v.lead_time.value]
    unit = max(used, key=lambda u: to_minutes(1, u, cal), default=TimeUnit.MINUTE)

    def told(minutes: float, about: bool = True) -> str:
        return say(minutes, unit, cal, about)

    def step(i: str) -> dict[str, Any]:
        return {"activity_id": i, "name": names[i], "kind": by_id[i].step_kind.value,
                "time": told(known[i])}

    longest_first = sorted((i for i in route if known[i]), key=lambda i: -known[i])

    # The journey: one stop per step on the longest route, in order.
    own = set(route) if len(route) <= MOST_STOPS else set(longest_first[:OWN_STOP])
    runs: list[list[str]] = []
    for i in route:
        if i not in own and runs and runs[-1][-1] not in own:
            runs[-1].append(i)
        else:
            runs.append([i])
    stops, at = [], 0.0
    for run in runs:
        minutes = sum(known[i] for i in run)
        unknown = [i for i in run if lead[i] is None]
        stops.append({**step(run[0]), "name": names[run[0]] if len(run) == 1 else f"{len(run)} shorter steps",
                      "steps": [names[i] for i in run], "start": at / total * 100.0,
                      "share": minutes / total * 100.0,
                      "time": None if len(unknown) == len(run) else told(minutes)})
        at += minutes
    suppliers = [n for n in model.nodes if isinstance(n, ExternalParty)
                 and any(e.source == n.id and e.target == route[0] for e in model.edges)]
    begin = suppliers[0].name if suppliers else None

    # A hundred squares.
    named = longest_first[:NAMED]
    rest = [i for i in longest_first if i not in named]
    parts = [known[i] for i in named] + ([sum(known[i] for i in rest)] if rest else [])
    counts = hundred(parts)
    squares = [{**step(i), "count": n} for i, n in zip(named, counts, strict=False)]
    if rest:
        squares.append({"activity_id": None, "kind": None, "count": counts[-1], "time": told(parts[-1]),
                        "name": names[rest[0]] if len(rest) == 1 else f"The other {len(rest)} steps"})

    # Hands-on work inside the whole, as areas. Only when it is known for the whole route.
    work = [times.get(i, (None, None))[1] for i in route]
    hands = None
    if not missing and None not in work:
        share = min(1.0, sum(w for w in work if w is not None) / total)
        hands = {"work": told(share * total), "rest": told((1 - share) * total),
                 "side": share ** 0.5 * 100.0, "none": share == 0}

    # What has to stay, and what can change.
    stay_total = sum(kept[i] for i in route)
    ask_total = sum(known[i] for i in route if ask[i])
    whole = whole or Whole(model, analysis, scope)
    split = _parts(stay_total, ask_total, sum(whole.value.get(i, 0.0) for i in route if not ask[i]), total, told)
    stays = None
    if stay_total + ask_total > 0:
        stays = {"parts": split,
                 "steps": [{**step(i), "time": told(kept[i]), "reason": held[i].reason}
                           for i in route if kept[i] > 0],
                 "asks": [names[i] for i in route if ask[i] and known[i]]}

    # What if: every combination of the best steps, so that the room can try them.
    options = [x for x in whole.levers() if x.saved > 1e-9][:NAMED]
    results = {}
    for n in range(len(options) + 1):
        for chosen in combinations([x.activity_id for x in options], n):
            cut = whole.halves(chosen)
            after = whole.after(cut)
            results["+".join(sorted(chosen))] = {
                "after": told(after), "saves": told(whole.total - after) if chosen else None,
                "width": after / whole.total * 100.0,
                # Another route takes over, or only some items go this way.
                "limited": whole.total - after < sum(cut.values()) - 1e-6}

    # How sure the numbers are, in one sentence.
    weight: dict[str, float] = {}
    for i in route:
        lt = by_id[i].lead_time
        source = lt.provenance.source.value if lt else "Derived"
        weight[source] = weight.get(source, 0.0) + known[i]
    guessed = hundred([weight.get("Assumption", 0.0) + weight.get("TeamEstimate", 0.0),
                       sum(v for s, v in weight.items() if s in SOURCES
                           and s not in ("Assumption", "TeamEstimate"))])[0]

    top = longest_first[0]
    return {
        "state": "value", "total": told(total), "at_least": bool(missing), "missing": missing,
        "from": begin, "to": next((n.name for n in model.nodes if n.type == "Customer" and n.name), None),
        "parts": split, "other_route": _other_route(whole, g, told),
        "stops": stops, "beside": [names[i] for i in lead if i not in route],
        "biggest": {**step(top), "count": counts[0], "whole_stays": top in held and held[top].whole},
        "squares": squares, "hands": hands, "stays": stays,
        "what_if": {"options": [{**step(x.activity_id), "saves": told(x.saved), "open": told(x.open)}
                                for x in options], "results": results, "average": whole.average,
                    "before": told(whole.total)} if options else None,
        "settle": step(max(asked, key=lambda i: known[i])) if (
            asked := [i for i in route if ask[i] and known[i]]) else None,
        "guessed": guessed,
    }
