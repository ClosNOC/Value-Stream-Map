"""The tools an AI assistant can call.

These are thin adapters over the same services the web workspace uses. They
add no rules and calculate nothing: every number comes from the deterministic
engine and is returned with its kind and tag.

Guardrails, enforced here and not left to the assistant's good behaviour:

- There is no tool that publishes a version, acknowledges a warning or
  changes a published version. Those are decisions for a person.
- Editing tools exist only when edits are enabled, and work on drafts only.
- Every edit is written to the audit log under the assistant's actor name.
- A value entered by an assistant is recorded as an assumption unless the
  caller states where it came from.
"""

from __future__ import annotations

from typing import Any

from pydantic import TypeAdapter, ValidationError

from vsm.analytics.results import Analysis, MetricResult
from vsm.analytics.targets import stream_targets
from vsm.domain.model import Activity, EdgeType
from vsm.domain.rules import CATALOGUE
from vsm.domain.valuestream import ValueStream
from vsm.integration.exchange import export_document, parse_document
from vsm.modeling.operations import Operation
from vsm.modeling.service import Immutable, Invalid, ModelingService, NotFound, problems_of
from vsm.persistence.store import Store, VersionRecord, new_id
from vsm.projections.insights import insights
from vsm.projections.start import starting_points

_OPERATIONS = TypeAdapter(list[Operation])

TAGS = {
    "S": "stated in the reference text",
    "F": "read from a figure in the reference",
    "P": "provisional, awaiting reference material",
    "X": "extension by this project, not from the reference",
}


class ToolError(Exception):
    """A problem to report back to the assistant in plain words."""


def _metric(m: MetricResult) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": m.id, "label": m.label, "state": m.state.value, "display": m.display,
        "value": m.value, "unit": m.unit, "kind": m.kind.value,
        "origin": TAGS[m.tag], "citation": m.citation,
    }
    if m.scope_id:
        out["activity_id"] = m.scope_id
    if m.reason:
        out["reason"] = m.reason
    if m.entity_ids and m.state.value != "value":
        out["affected_ids"] = m.entity_ids
    return out


class MapTools:
    def __init__(self, store: Store, *, allow_edits: bool = False,
                 actor: str = "ai:assistant") -> None:
        self.store = store
        self.service = ModelingService(store)
        self.allow_edits = allow_edits
        self.actor = actor

    # ---- helpers -------------------------------------------------------------

    def _version(self, version_id: str) -> VersionRecord:
        try:
            return self.service.version(version_id)
        except NotFound:
            raise ToolError(f"There is no version with id {version_id}. "
                            "Call list_maps to see the ids.") from None

    def _summary(self, v: VersionRecord, result: Analysis) -> dict[str, Any]:
        shown = result.source_metrics
        if result.structure == "graph":
            shown = [m for m in result.extension_metrics if m.graph_derived]
        return {
            "version_id": v.id, "version_number": v.number, "status": v.status,
            "structure": result.structure,
            "summary_metrics": [_metric(m) for m in shown],
            "open_issues": len(result.issues),
            "errors": [i.message for i in result.issues if i.severity == "error"],
        }

    # ---- reading ---------------------------------------------------------------

    def list_maps(self) -> list[dict[str, Any]]:
        return [{
            "model_id": m["id"], "name": m["name"],
            "request": m["value_stream"]["request"],
            "deliverable": m["value_stream"]["deliverable"],
            "customer": m["value_stream"]["customer"],
            "organization": m["organization"],
            "improved_version_of": m["improves"]["name"] if m["improves"] else None,
            "latest_version_id": m["latest_version_id"],
            "latest_version_number": m["latest_number"],
            "latest_version_status": m["latest_status"],
        } for m in self.service.list_models()]

    @staticmethod
    def _judged(a: Activity) -> dict[str, Any]:
        """What people recorded about a step besides its times. Without it an assistant cannot
        say why the advice is what it is. Only what is there is given."""
        def part(x: Any) -> str:
            t = x.time
            return "all of it" if t is None else "none" if t.value == 0 else f"{t.value:g} {t.unit.value}"
        out: dict[str, Any] = {}
        if a.fixed_time is not None:
            out["time_that_has_to_stay"] = {"how_much": part(a.fixed_time), "why": a.fixed_time.reason}
        if a.value_time is not None:
            out["work_that_adds_value"] = part(a.value_time)
        if a.throughput_limit is not None:
            t = a.throughput_limit
            out["limit"] = f"{t.quantity:g} {t.unit_of_work} per {t.period.value}"
        if a.risk or a.risk_level:
            out["risk"] = {"level": a.risk_level.value if a.risk_level else None, "what": a.risk}
        if a.control:
            out["control"] = a.control
        notes = {k: n for k in ("lead_time", "process_time", "percent_complete_accurate")
                 if (v := getattr(a, k)) is not None and (n := v.provenance.note)}
        return {**out, **({"notes": notes} if notes else {})}

    def get_map(self, version_id: str) -> dict[str, Any]:
        v = self._version(version_id)
        g = v.graph
        result = self.service.analysis(v)
        values = {x.activity_id: x for x in result.activity_values}
        functions = {f.id: f.name for f in g.functions}
        names = {n.id: n.name for n in g.nodes}

        def entered(a: Activity, attr: str) -> str | None:
            value = getattr(a, attr)
            return value.provenance.source.value if value is not None else None

        activities = []
        for a in g.activities():
            x = values[a.id]
            activities.append({
                "id": a.id, "name": a.name, "level": a.level, "parent_id": g.parent_of(a.id),
                "function": functions.get(a.function_id) if a.function_id
                else names.get(a.performed_by) if a.performed_by else None,
                "lead_time": x.lead_time.display if x.lead_time else None,
                "process_time": x.process_time.display if x.process_time else None,
                "percent_complete_accurate": x.percent_complete_accurate.display
                if x.percent_complete_accurate else None,
                "metrics_rolled_up_from_steps": x.rolled_up,
                "value_sources": {k: s for k in ("lead_time", "process_time",
                                                 "percent_complete_accurate")
                                  if (s := entered(a, k))},
                "outgoing_work": a.split_mode.value if a.split_mode else None,
                "incoming_work": a.join_mode.value if a.join_mode else None,
                "unit_of_work": a.unit_of_work, "location": a.location,
                "people": a.resource_count,
                **self._judged(a),
                "steps_inside": [c.id for c in g.children_of(a.id)],
            })
        flows = []
        for e in g.edges:
            if e.type is EdgeType.CONTAINS:
                continue
            flow: dict[str, Any] = {"id": e.id, "type": e.type.value, "from": e.source,
                                    "to": e.target}
            if e.share is not None:
                flow["share"] = e.share
            if e.is_rework:
                flow["rework"] = True
            if e.medium:
                flow["medium"] = e.medium.value
            if e.queue:
                flow["queue"] = e.queue.model_dump(mode="json", exclude_none=True)
            if e.note:
                flow["note"] = e.note
            flows.append(flow)
        overview = self.service.model_overview(v.model_id)
        return {
            "name": overview["name"],
            "version": {"id": v.id, "number": v.number, "status": v.status,
                        "editable": v.status == "draft" and self.allow_edits},
            "value_stream": overview["value_stream"].model_dump(mode="json", exclude_none=True),
            "charter_scope": v.scope.model_dump(mode="json", exclude_none=True) if v.scope else None,
            "calendar_hours_per_day": g.calendar.hours_per_day,
            "functions": [{"id": f.id, "name": f.name} for f in g.functions],
            "activities": activities,
            "other_nodes": [{"id": n.id, "type": n.type.value, "name": n.name}
                            for n in g.nodes if not isinstance(n, Activity)],
            "flows": flows,
            **{k: val for k, val in self._summary(v, result).items()
               if k in ("structure", "summary_metrics", "open_issues")},
        }

    def get_metrics(self, version_id: str) -> dict[str, Any]:
        v = self._version(version_id)
        r = self.service.analysis(v)
        return {
            "note": "Calculated by the platform's deterministic engine. Quote these values; "
                    "do not recompute or estimate them. The activity ratio is not a "
                    "value-added ratio.",
            "engine_version": r.engine_version,
            "calendar_hours_per_day": r.calendar.hours_per_day,
            "structure": r.structure,
            "reference_metrics": [_metric(m) for m in r.source_metrics],
            "project_extension_metrics": [_metric(m) for m in r.extension_metrics],
            "per_activity_metrics": [_metric(m) for m in r.activity_metrics],
        }

    def explain_metric(self, version_id: str, metric_id: str,
                       activity_id: str | None = None) -> dict[str, Any]:
        v = self._version(version_id)
        r = self.service.analysis(v)
        pool = r.source_metrics + r.extension_metrics + r.activity_metrics
        match = [m for m in pool if m.id == metric_id and m.scope_id == activity_id]
        if not match:
            known = sorted({m.id for m in pool})
            raise ToolError(f"No metric {metric_id!r}"
                            + (f" for activity {activity_id!r}" if activity_id else "")
                            + f". Known metric ids: {', '.join(known)}. Per-activity metrics "
                              "need an activity_id.")
        m = match[0]
        e = m.explanation
        return {**_metric(m), "specified_in": m.spec,
                "formula": e.formula if e else None,
                "inputs": [i.model_dump(mode="json") for i in e.inputs] if e else [],
                "assumptions": e.assumptions if e else []}

    def list_issues(self, version_id: str) -> list[dict[str, Any]]:
        v = self._version(version_id)
        out = []
        for i in self.service.issues_with_acknowledgements(v, self.service.analysis(v)):
            out.append({
                "rule_id": i["rule_id"], "severity": i["severity"], "message": i["message"],
                "origin": TAGS[i["tag"]], "citation": i["citation"],
                "affected_ids": i["entity_ids"],
                "acknowledged_by_a_person": i["acknowledgement"],
            })
        return out

    def _company(self, organization: str | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """One company's view. Companies are never mixed: with several and none named, the
        second value asks which one."""
        c = self.service.company(organization)
        known = [x["name"] for x in c["companies"]]
        if organization is None and len(known) > 1:
            return c, {"companies": c["companies"],
                       "note": "There are several companies. Call this again with organization set "
                               "to one of these names (an empty name means maps not filed under a "
                               "company). Ask the person which one if it is not clear."}
        if organization is not None and " ".join(organization.casefold().split()) not in {
                " ".join(n.casefold().split()) for n in known}:
            raise ToolError(f"There is no company named {organization!r}. "
                            f"Known companies: {', '.join(n or '(none)' for n in known)}.")
        return c, None

    def get_company_overview(self, organization: str | None = None) -> dict[str, Any]:
        c, which = self._company(organization)
        if which is not None:
            return which
        names = {s["model_id"]: s["name"] for s in c["streams"]}
        return {
            "organization": c["organization"],
            "where_to_start": c["start"],
            "value_streams": [{**{k: s[k] for k in (
                "model_id", "name", "kind", "request", "deliverable", "customer", "version_id",
                "status", "demand_rate", "activities", "headline", "open_issues", "boundaries",
                "improves_model_id")},
                "time_start_to_finish": {"longest_route": s["total"], "at_least": s["at_least"],
                                         "note": "The figure people see first. The end-to-end lead time in "
                                                 "headline is the average over the routes, where they differ."}}
                for s in c["streams"]],
            "links_between_streams": [
                {"from": names[link["from_model_id"]], "to": names[link["to_model_id"]],
                 "kind": link["kind"], "description": link["description"]}
                for link in c["links"]],
            "shared_dependencies": [
                {"kind": d["kind"], "also": d["kinds"][1:], "name": d["name"], "roles": d["roles"],
                 "used_by_streams": [s["name"] for s in d["streams"]],
                 "activities": [f"{s['name']}: {a['name']}" for s in d["streams"]
                                for a in s["activities"]]}
                for d in c["dependencies"]],
            "note": "Dependencies list every function, site, system, supplier, regulator and "
                    "customer with the activities that rely on it, most widely used first. A "
                    "stream with improves_model_id is a plan for the same work: it is left out of "
                    "the dependencies and of where_to_start.",
        }

    def get_improvement_targets(self, version_id: str | None = None,
                                organization: str | None = None) -> dict[str, Any]:
        """Where to look first, for one stream or for the whole company."""
        if version_id is not None:
            v = self._version(version_id)
            result = self.service.analysis(v)
            targets = self.service.targets(version_id)
            found = insights(v.graph, result, v.scope)
            more = {
                "where_to_start": starting_points(stream_targets(v.graph, v.scope, result), found, v.graph),
                "what_would_help_most": {
                    "measure": "time from start to finish"
                               + (", averaged over the routes" if found["average"] else ""),
                    "if": "half of the time that can change were taken out of one step",
                    "steps": [{k: x[k] for k in ("activity_id", "name", "open", "saves", "share_display")}
                              for x in found["levers"]],
                    "not_offered_until_a_person_answers": found["to_settle"]}}
        else:
            c, which = self._company(organization)
            if which is not None:
                return which
            targets, more = c["targets"], {"where_to_start": c["start"]}
        return {
            **more,
            "note": "Places to investigate, derived by fixed rules from recorded values "
                    "(a project extension, not from the reference). They are not conclusions: "
                    "check each caution, and remember that many recorded values are assumptions. "
                    "Categories are listed in order: capacity, risk, delay, quality, queue, data.",
            "targets": [{k: t[k] for k in ("category", "title", "evidence", "caution", "basis",
                                           "entity_ids", *(("stream", "version_id")
                                                           if "stream" in t else ()))}
                        for t in targets],
        }

    def list_rules(self) -> list[dict[str, Any]]:
        return [{"id": r.id, "title": r.title, "severity": r.severity.value,
                 "origin": TAGS[r.tag.value], "citation": r.citation, "specified_in": r.spec}
                for r in CATALOGUE]

    def export_map(self, version_id: str) -> dict[str, Any]:
        v = self._version(version_id)
        overview = self.service.model_overview(v.model_id)
        return export_document(overview["name"], overview["value_stream"], v.scope, v.graph)

    # ---- editing (drafts only; registered only when edits are enabled) -----------

    def _require_edits(self) -> None:
        if not self.allow_edits:
            raise ToolError("Editing is switched off for this connection.")

    def _apply(self, version_id: str, operations: list[dict[str, Any]]) -> dict[str, Any]:
        self._require_edits()
        try:
            parsed = _OPERATIONS.validate_python(operations)
        except ValidationError as exc:
            raise ToolError("The operations are not valid: " + "; ".join(problems_of(exc))) from None
        if any(op.op == "replace_graph" for op in parsed):
            raise ToolError("replace_graph is not available to assistants. Make the change "
                            "with add, update and remove operations so it can be reviewed.")
        try:
            v = self.service.apply(version_id, parsed, self.actor)
        except NotFound:
            raise ToolError(f"There is no version with id {version_id}.") from None
        except Immutable:
            raise ToolError("That version is published and cannot be changed. Call new_draft "
                            "to start an editable draft from it.") from None
        except Invalid as exc:
            raise ToolError("Nothing was changed. " + "; ".join(exc.problems)) from None
        return {"applied_operations": len(parsed), **self._summary(v, self.service.analysis(v))}

    def create_map(self, name: str, request: str, deliverable: str,
                   customer: str) -> dict[str, Any]:
        self._require_edits()
        try:
            vs = ValueStream(name=name, request=request, deliverable=deliverable, customer=customer)
        except ValidationError as exc:
            raise ToolError("; ".join(problems_of(exc))) from None
        model_id, version_id = self.service.create_model(vs, name, self.actor)
        self.service.apply(version_id, _OPERATIONS.validate_python([
            {"op": "add_node", "node": {"id": "customer", "type": "Customer", "name": customer}},
        ]), self.actor)
        return {"model_id": model_id, "version_id": version_id, "customer_node_id": "customer",
                "next": "Add activities with add_activity, then connect them with add_flow. "
                        "The customer's request is a work flow from 'customer' to the first "
                        "activity, and the delivery is a work flow from the last activity "
                        "to 'customer'."}

    def import_map(self, document: dict[str, Any]) -> dict[str, Any]:
        self._require_edits()
        doc, problems = parse_document(document)
        if doc is None:
            raise ToolError("Nothing was imported. " + "; ".join(problems))
        model_id, version_id = self.service.create_model(
            doc.value_stream, doc.name, self.actor, doc.graph, doc.scope)
        return {"model_id": model_id, "version_id": version_id}

    def new_draft(self, version_id: str) -> dict[str, Any]:
        self._require_edits()
        try:
            return {"version_id": self.service.new_draft(version_id, self.actor)}
        except NotFound:
            raise ToolError(f"There is no version with id {version_id}.") from None
        except Invalid as exc:
            raise ToolError("; ".join(exc.problems)) from None

    @staticmethod
    def _duration(value: float | None, unit: str, source: str, note: str | None) -> dict | None:
        if value is None:
            return None
        provenance: dict[str, Any] = {"source": source}
        if note:
            provenance["note"] = note
        return {"value": value, "unit": unit, "provenance": provenance}

    def add_activity(self, version_id: str, name: str, *, lead_time: float | None = None,
                     lead_time_unit: str = "day", process_time: float | None = None,
                     process_time_unit: str = "min",
                     percent_complete_accurate: float | None = None,
                     function_name: str | None = None, parent_activity_id: str | None = None,
                     value_source: str = "Assumption", value_note: str | None = None,
                     unit_of_work: str | None = None, location: str | None = None,
                     people: int | None = None) -> dict[str, Any]:
        self._require_edits()
        v = self._version(version_id)
        ops: list[dict[str, Any]] = []
        function_id = None
        if function_name:
            existing = next((f for f in v.graph.functions
                             if f.name.casefold() == function_name.casefold()), None)
            if existing:
                function_id = existing.id
            else:
                function_id = new_id()[:8]
                ops.append({"op": "set_header", "functions": [
                    *(f.model_dump(mode="json") for f in v.graph.functions),
                    {"id": function_id, "name": function_name}]})
        level = 1
        if parent_activity_id:
            parent = v.graph.node(parent_activity_id)
            if not isinstance(parent, Activity):
                raise ToolError(f"{parent_activity_id!r} is not an activity in this version.")
            level = parent.level + 1
        note = value_note or "Entered through an AI assistant"
        activity_id = "a-" + new_id()[:8]
        node: dict[str, Any] = {
            "id": activity_id, "type": "Activity", "name": name, "level": level,
            "function_id": function_id,
            "lead_time": self._duration(lead_time, lead_time_unit, value_source, note),
            "process_time": self._duration(process_time, process_time_unit, value_source, note),
            "percent_complete_accurate": None if percent_complete_accurate is None else {
                "percent": percent_complete_accurate,
                "provenance": {"source": value_source, "note": note}},
            "unit_of_work": unit_of_work, "location": location, "resource_count": people,
        }
        ops.append({"op": "add_node", "node": node})
        if parent_activity_id:
            ops.append({"op": "add_edge", "edge": {"id": "c-" + new_id()[:8], "type": "Contains",
                                                   "source": parent_activity_id,
                                                   "target": activity_id}})
        return {"activity_id": activity_id, **self._apply(version_id, ops)}

    def add_flow(self, version_id: str, from_id: str, to_id: str, *,
                 flow_type: str = "WorkFlow", share: float | None = None,
                 queue_count: float | None = None, queue_unit: str | None = None,
                 medium: str | None = None, note: str | None = None) -> dict[str, Any]:
        self._require_edits()
        edge: dict[str, Any] = {"id": "e-" + new_id()[:8], "type": flow_type, "source": from_id,
                                "target": to_id, "share": share, "medium": medium, "note": note}
        if queue_count is not None or queue_unit:
            edge["queue"] = {"count": queue_count, "unit_of_work": queue_unit}
        return {"flow_id": edge["id"],
                **self._apply(version_id, [{"op": "add_edge", "edge": edge}])}

    def apply_operations(self, version_id: str,
                         operations: list[dict[str, Any]]) -> dict[str, Any]:
        return self._apply(version_id, operations)
