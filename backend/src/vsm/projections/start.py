"""Where to start: one answer, the same on every screen and for AI assistants (X; 8.17).

Two questions, never blended: what limits how much gets through, and what would make it faster.
"""

from __future__ import annotations

from typing import Any

from vsm.analytics.targets import Target
from vsm.domain.model import ModelGraph


def starting_points(targets: list[Target], found: dict[str, Any], model: ModelGraph) -> dict[str, Any]:
    """From the targets of a map and its insights."""
    full = max((t for t in targets if t.category == "capacity"), key=lambda t: t.magnitude, default=None)
    load = next((c for c in found["capacity"] if full and c["activity_id"] == full.entity_ids[0]), None)
    best = found["levers"][0] if found["levers"] else None
    steps = model.activities_in_scope(None)
    blank = sum(a.throughput_limit is None for a in steps)
    # The fullest step known is not proof of what limits the volume.
    only = "" if not blank else " It is the only step with a limit recorded, so another could be fuller." \
        if blank == len(steps) - 1 else f" {blank} of {len(steps)} steps have no limit recorded yet."
    unsure = sum(e["width"] for e in found["evidence"] if e["source"] in ("Assumption", "TeamEstimate"))
    average = " on average" if found["average"] else ""
    missing = found["missing"] if best else 0
    doubt = [f"{missing} {'step has' if missing == 1 else 'steps have'} no time yet, so this can change."
             if missing else "",
             "" if not found["evidence"] or unsure <= 0 else
             "All of these times are estimates. Measure before deciding." if unsure >= 99.95 else
             f"{unsure:.0f}% of this time is estimated. Measure the big steps before deciding."]
    return {
        "volume": {"activity_id": full.entity_ids[0], "name": full.title.rsplit(":", 1)[0],
                   "says": load["says"] + only, "over": full.magnitude >= 100,
                   "bars": load["bars"],
                   "magnitude": full.magnitude} if full and load else None,
        "time": {"activity_id": best["activity_id"], "name": best["name"],
                 "says": f"Taking out half of what can change there saves {best['saves']}{average}.",
                 "magnitude": best["saved_minutes"]} if best else None,
        "settle": found["to_settle"][0] if found["to_settle"] else None,
        "unsure": " ".join(d for d in doubt if d) or None,
    }


def same_answer(story: dict[str, Any], found: dict[str, Any]) -> None:
    """The Time tab names the step that the Analysis and the Overview name."""
    if story.get("gain") is None:
        return
    best = found["levers"][0] if found["levers"] else None
    story["gain"] = {k: best[k] for k in ("activity_id", "name", "open")} if best else None
    for row in story["rows"]:
        row["gain"] = bool(best) and row["activity_id"] == best["activity_id"]
