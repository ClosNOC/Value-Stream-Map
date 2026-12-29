"""Before and after: a current map beside its improved version (X).

Derived, never stored (docs/FileFormat.md, Comparison). Formulas: MetricDictionary
section 8.1.
"""

from __future__ import annotations

import math
from typing import Any

from vsm.analytics.necessary import necessary_times, step_minutes
from vsm.analytics.results import Analysis, MetricResult, show_percent
from vsm.domain.model import ModelGraph
from vsm.domain.quantities import TimeUnit, to_minutes
from vsm.domain.valuestream import percent_improvement
from vsm.projections.insights import plain
from vsm.projections.presentation import say
from vsm.projections.views import conventional_map

# What is compared, the metric ids that carry it on a serial and on a branching map, and
# whether a lower value is the improvement.
ROWS = [
    ("lead", "Time from start to finish", ("TOTAL_LT", "E2E_LT_GRAPH"), True),
    ("work", "Hands-on work", ("TOTAL_PT", "WORK_CONTENT_GRAPH"), True),
    ("ratio", "Share of the time spent working", ("ACTIVITY_RATIO", "ACTIVITY_RATIO_GRAPH"), False),
    ("quality", "Work passed on right first time", ("ROLLED_PCA", "ROLLED_PCA_GRAPH"), False),
]


def _find(analysis: Analysis, ids: tuple[str, ...]) -> MetricResult | None:
    found = [*analysis.source_metrics, *analysis.extension_metrics]
    for m in found:
        if m.id in ids and m.state.value == "value":
            return m
    return next((m for m in found if m.id in ids), None)


def _amount(m: MetricResult | None, graph: ModelGraph) -> float | None:
    """A comparable number: minutes for a duration, the percentage for a ratio."""
    if m is None or m.value is None:
        return None
    if m.unit in {u.value for u in TimeUnit}:
        return to_minutes(m.value, TimeUnit(m.unit), graph.calendar)
    return m.value


def _row(key: str, label: str, ids: tuple[str, ...], lower_is_better: bool,
         before: tuple[ModelGraph, Analysis], after: tuple[ModelGraph, Analysis]) -> dict[str, Any]:
    mb, ma = _find(before[1], ids), _find(after[1], ids)
    b, a = _amount(mb, before[0]), _amount(ma, after[0])
    row: dict[str, Any] = {
        "id": key, "label": label,
        "before": mb.display if mb and mb.display else None,
        "after": ma.display if ma and ma.display else None,
        "change": None, "verdict": None,
    }
    if b is None or a is None:
        row["change"] = "cannot be compared yet: a figure is missing"
    elif math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12):
        row["change"], row["verdict"] = "no change", "same"
    elif b == 0:
        row["change"] = "was zero"
    else:
        pct = show_percent(percent_improvement(b, a))
        duration = key in ("lead", "work")
        word = ("shorter" if a < b else "longer") if duration else ("lower" if a < b else "higher")
        row["change"] = f"{pct} {word}"
        row["verdict"] = "better" if (a < b) == lower_is_better else "worse"
    return row


def _said(minutes: float | None, graph: ModelGraph) -> str | None:
    """The total as said aloud on a slide (MetricDictionary section 8.13)."""
    if not minutes:
        return None
    cal = graph.calendar
    unit = TimeUnit.HOUR if minutes < 3 * cal.minutes_per_day else TimeUnit.DAY
    return say(minutes, unit, cal)


def _said_change(before: float | None, after: float | None) -> str | None:
    if not before or not after:
        return None
    if math.isclose(before, after, rel_tol=1e-9):
        return "no change"
    return f"{show_percent(percent_improvement(before, after))} {'shorter' if after < before else 'longer'}"


def _doubts(before: tuple[ModelGraph, Analysis], after: tuple[ModelGraph, Analysis]) -> list[str]:
    """Steps that the plan makes shorter than the time marked today as having to stay."""
    cal, out = before[0].calendar, []
    then = step_minutes(*after)
    here = {a.id for a in after[0].activities()}
    held = necessary_times(*before)
    for a in before[0].activities_in_scope(None):
        if a.id not in held or held[a.id].minutes <= 0:
            continue
        new = then.get(a.id, (None, None))[0] if a.id in here else 0.0
        if new is None or new >= held[a.id].minutes - 1e-6:
            continue
        plan = f"takes {plain(new, cal)}" if a.id in here else "is gone"
        out.append(f"{a.name}: today {plain(held[a.id].minutes, cal)} is marked as time that has "
                   f"to stay, but in the improved version the step {plan}. Is that allowed?")
    return out


def compare(before_name: str, before: tuple[ModelGraph, Analysis],
            after_name: str, after: tuple[ModelGraph, Analysis]) -> dict[str, Any]:
    bg, ag = before[0], after[0]
    views = conventional_map(bg, before[1]), conventional_map(ag, after[1])
    b_steps = {b["id"]: b for b in views[0]["blocks"]}
    a_steps = {b["id"]: b for b in views[1]["blocks"]}

    def brief(step: dict[str, Any]) -> dict[str, Any]:
        return {"id": step["id"], "name": step["name"], "step_kind": step["step_kind"],
                "lead_time": step["lead_time"], "process_time": step["process_time"]}

    changed = []
    for sid, a in a_steps.items():
        b = b_steps.get(sid)
        if b is None:
            continue
        what = []
        if b["name"] != a["name"]:
            what.append(f"renamed from \u201c{b['name']}\u201d")
        if b["lead_time"] != a["lead_time"]:
            what.append(f"time {b['lead_time'] or 'not recorded'} \u2192 {a['lead_time'] or 'not recorded'}")
        if b["process_time"] != a["process_time"]:
            what.append(f"hands-on {b['process_time'] or 'not recorded'} \u2192 "
                        f"{a['process_time'] or 'not recorded'}")
        if b["step_kind"] != a["step_kind"]:
            what.append(f"now drawn as {a['step_kind'].lower()}")
        if what:
            changed.append({**brief(a), "what": "; ".join(what)})

    bars = [v["time_bar"] for v in views]
    longest = max((bar.get("total_minutes") or 0.0) for bar in bars)
    for bar in bars:
        total = bar.get("total_minutes")
        bar["scale"] = (total / longest * 100.0) if total and longest else None

    rows = [_row(k, label, ids, lower, before, after) for k, label, ids, lower in ROWS]
    lead = rows[0]
    stories = [v["time_story"] for v in views]
    totals = [bar.get("total_minutes") for bar in bars]
    partial = any(t["at_least"] for t in stories)
    said_change = "cannot be compared yet: some times are missing" if partial else _said_change(*totals)
    if any(t["versus_end_to_end"] for t in stories) and not partial and all(totals):
        # The first figure is the one every other page shows: the longest route.
        better = None if said_change is None else "same" if said_change == "no change" else \
            "better" if totals[1] < totals[0] else "worse"
        rows.insert(0, {"id": "longest", "label": "Time from start to finish", "before": stories[0]["total"],
                        "after": stories[1]["total"], "change": said_change, "verdict": better})
        lead["label"] = "The same, on average over the routes"
        lead = rows[0]
    headline = None
    if lead["before"] and lead["after"]:
        headline = (f"From {lead['before']} to {lead['after']} from start to finish"
                    + (f": {lead['change']}." if lead["verdict"] else "."))
    notes = []
    if any(t["versus_end_to_end"] for t in stories):
        notes.append("Items take different routes. The first figure and the bars are the longest route.")
    doubts = _doubts(before, after)
    if bg.calendar != ag.calendar:
        notes.append("The two maps use different working-time calendars, so days on one are "
                     "not the same length as days on the other.")
    return {
        "state": "value", "reason": None, "headline": headline,
        "before_name": before_name, "after_name": after_name,
        "rows": rows,
        "removed": [brief(s) for sid, s in b_steps.items() if sid not in a_steps],
        "added": [brief(s) for sid, s in a_steps.items() if sid not in b_steps],
        "changed": changed,
        "unchanged": sum(1 for sid in a_steps if sid in b_steps) - len(changed),
        "before_bar": bars[0], "after_bar": bars[1],
        "said": [_said(bar.get("total_minutes"), graph) for bar, graph in zip(bars, (bg, ag), strict=True)],
        # The change of what the slide says and draws, which is the longest route.
        "said_change": said_change, "doubts": doubts,
        "notes": notes,
    }
