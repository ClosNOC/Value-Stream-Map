"""The company-wide projection: value streams, how they depend on each other
and on shared suppliers, systems, functions and sites, and where to look first.

Like every projection it holds no facts of its own. It is assembled
from the latest version of each model and the engine's results for it.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from vsm.analytics.levers import Whole
from vsm.analytics.results import Analysis
from vsm.analytics.targets import CATEGORIES, TITLES, Target
from vsm.domain.company import StreamLink
from vsm.domain.model import Activity, Customer, EdgeType, ExternalParty, InformationSystem
from vsm.domain.valuestream import CharterScope, ValueStream, ValueStreamKind
from vsm.projections.insights import insights
from vsm.projections.presentation import presentation
from vsm.projections.start import starting_points


PARTIES = ("Function", "Customer", "ExternalParty")


@dataclass
class StreamEntry:
    model_id: str
    name: str
    value_stream: ValueStream
    version_id: str
    version_number: int
    status: str
    graph: Any  # ModelGraph
    scope: CharterScope | None
    analysis: Analysis
    targets: list[Target]


def _key(name: str) -> str:
    return " ".join(name.casefold().split())


def _headline(analysis: Analysis) -> list[dict[str, Any]]:
    shown = analysis.source_metrics
    if analysis.structure == "graph":
        shown = [m for m in analysis.extension_metrics if m.graph_derived]
    return [{"id": m.id, "label": m.label, "state": m.state.value, "display": m.display,
             "reason": m.reason, "graph_derived": m.graph_derived} for m in shown]


def _start(rows: list[tuple[StreamEntry, dict[str, Any]]], label: dict[str, str]) -> dict[str, Any]:
    """The company's answer: the fullest step, and the largest saving in customer-facing work."""
    out: dict[str, Any] = {"volume": None, "time": None}
    for kind in out:
        found = [(s[kind], e, s) for e, s in rows if s[kind]
                 and (kind == "volume" or e.value_stream.kind is ValueStreamKind.CUSTOMER_FACING)]
        if found:
            x, e, s = max(found, key=lambda f: f[0]["magnitude"])
            out[kind] = {**x, "model_id": e.model_id, "version_id": e.version_id,
                         "stream": label[e.model_id], "unsure": s["unsure"]}
    return out


def company_overview(entries: list[StreamEntry], links: list[StreamLink],
                     designs: dict[str, str] | None = None) -> dict[str, Any]:
    """`designs`: improved versions among the entries, with the map each one improves. They are
    a plan for the same work, so they add no dependency and no place to look."""
    designs = designs or {}
    titles = Counter(e.value_stream.name for e in entries if e.model_id not in designs)
    label = {e.model_id: e.value_stream.name if e.model_id not in designs
             and titles[e.value_stream.name] == 1 else e.name for e in entries}
    starts: list[tuple[StreamEntry, dict[str, Any]]] = []
    streams = []
    shared: dict[tuple[str, str], dict[str, Any]] = {}  # (kind, key) -> dependency record
    organizations: Counter[str] = Counter()

    def depend(kind: str, name: str, entry: StreamEntry, activity: Activity | None,
               role: str | None = None) -> None:
        if not name:
            return
        # A team that is also someone's customer is one party, not two.
        rec = shared.setdefault(("Party" if kind in PARTIES else kind, _key(name)),
                                {"kinds": set(), "name": name, "streams": {}, "roles": set()})
        rec["kinds"].add(kind)
        s = rec["streams"].setdefault(entry.model_id, {
            "model_id": entry.model_id, "name": label[entry.model_id], "version_id": entry.version_id,
            "activities": {}, "kinds": set(), "roles": set(), "inside": {}})
        s["kinds"].add(kind)
        if activity is not None:
            s["activities"][activity.id] = {"id": activity.id, "name": activity.name,
                                            "level": activity.level}
            above = entry.graph.parent_of(activity.id)
            while above is not None:
                s["inside"].setdefault(activity.id, set()).add(above)
                above = entry.graph.parent_of(above)
        if role:
            rec["roles"].add(role)
            s["roles"].add(role)

    for e in entries:
        g = e.graph
        if g.title_block.organization:
            organizations[g.title_block.organization] += 1
        level1 = g.activities_in_scope(None)
        demand = (e.scope.demand_rate if e.scope and e.scope.demand_rate else None) \
            or g.title_block.demand_rate
        whole = Whole(g, e.analysis, e.scope)
        talk = presentation(g, e.analysis, e.scope, whole)
        if e.model_id not in designs:
            starts.append((e, starting_points(e.targets, insights(g, e.analysis, e.scope, whole), g)))
        streams.append({
            # For the company's home page: the plain name, and the time in round numbers.
            "title": e.value_stream.name or e.name, "total": talk.get("total"),
            "at_least": talk.get("at_least", False),
            "model_id": e.model_id, "name": e.name, "improves_model_id": designs.get(e.model_id),
            "organization": (g.title_block.organization or "").strip() or None, "kind": e.value_stream.kind.value,
            "request": e.value_stream.request, "deliverable": e.value_stream.deliverable,
            "customer": e.value_stream.customer, "champion": e.value_stream.champion,
            "version_id": e.version_id, "version_number": e.version_number, "status": e.status,
            "demand_rate": None if demand is None else
            f"{demand.quantity:g} {demand.unit_of_work} / {demand.period.value}",
            "activities": len(level1),
            "activities_all_levels": len(g.activities()),
            "structure": e.analysis.structure,
            "headline": _headline(e.analysis),
            "open_issues": sum(1 for i in e.analysis.issues),
            "errors": sum(1 for i in e.analysis.issues if i.severity == "error"),
            "targets": len([t for t in e.targets if t.category != "data"]),
            "boundaries": [b.statement for b in e.scope.boundaries] if e.scope else [],
        })

        if e.model_id in designs:
            continue
        functions = {f.id: f.name for f in g.functions}
        by_id = {n.id: n for n in g.nodes}
        for a in g.activities():
            if a.function_id:
                depend("Function", functions[a.function_id], e, a)
            if a.location:
                depend("Site", a.location, e, a)
            if a.performed_by:
                depend("ExternalParty", by_id[a.performed_by].name, e, a, "performs work")
        for edge in g.edges:
            if edge.type is EdgeType.CONTAINS:
                continue
            s, t = by_id[edge.source], by_id[edge.target]
            for node, other, outgoing in ((s, t, True), (t, s, False)):
                if not isinstance(other, Activity):
                    continue
                if isinstance(node, InformationSystem):
                    depend("System", node.name, e, other)
                elif isinstance(node, ExternalParty | Customer):
                    kind = "Customer" if isinstance(node, Customer) else "ExternalParty"
                    if edge.type is EdgeType.INFORMATION_FLOW:
                        role = "exchanges information"
                    elif outgoing:
                        role = "supplies" if kind == "ExternalParty" else "requests"
                    else:
                        role = "receives"
                    depend(kind, node.name, e, other, role)
        for n in g.nodes:  # parties and systems drawn on a map but not yet connected
            if isinstance(n, InformationSystem):
                depend("System", n.name, e, None)
            elif isinstance(n, ExternalParty):
                depend("ExternalParty", n.name, e, None)
            elif isinstance(n, Customer):
                depend("Customer", n.name, e, None)

    dependencies = []
    for rec in shared.values():
        # A step inside a step that is already counted is the same reliance, not one more.
        per_stream = [{"model_id": s["model_id"], "name": s["name"], "version_id": s["version_id"],
                       "kinds": sorted(s["kinds"]), "roles": sorted(s["roles"]),
                       "activities": sorted((a for i, a in s["activities"].items()
                                             if not s["inside"].get(i, set()) & set(s["activities"])),
                                            key=lambda a: (a["level"], a["name"]))}
                      for s in rec["streams"].values()]
        kinds = [k for k in ("Function", "Customer", "ExternalParty", "Site", "System") if k in rec["kinds"]]
        dependencies.append({
            "kind": kinds[0], "kinds": kinds, "name": rec["name"], "roles": sorted(rec["roles"]),
            "stream_count": len(per_stream),
            "activity_count": sum(len(s["activities"]) for s in per_stream),
            "streams": sorted(per_stream, key=lambda s: s["name"]),
        })
    dependencies.sort(key=lambda d: (-d["stream_count"], -d["activity_count"], d["name"]))

    order = {c: i for i, c in enumerate(CATEGORIES)}
    targets = []
    for e in entries:
        for t in e.targets if e.model_id not in designs else ():
            targets.append({**t.model_dump(), "category_title": TITLES[t.category],
                            "model_id": e.model_id, "stream": label[e.model_id], "version_id": e.version_id})
    targets.sort(key=lambda t: (order[t["category"]], -t["magnitude"]))

    known = {e.model_id for e in entries}
    return {
        "view": "company",
        "organization": next(iter(organizations)) if len({_key(o) for o in organizations}) == 1 else None,
        "streams": streams,
        "start": _start(starts, label),
        "links": [link.model_dump(mode="json") for link in links
                  if link.from_model_id in known and link.to_model_id in known],
        "dependencies": dependencies,
        "target_categories": [{"id": c, "title": TITLES[c]} for c in CATEGORIES],
        "targets": targets,
        "note": "These are places worth a closer look, picked by fixed rules from the numbers "
                "recorded on the maps. They are this project's own rules, not the book's, and "
                "they are starting points for a conversation, not conclusions.",
    }
