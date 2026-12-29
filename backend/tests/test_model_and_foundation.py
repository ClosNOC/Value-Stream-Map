"""Operational model (section B) and foundation (section A) acceptance criteria."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

import pytest
from fixtures import activity, flow
from pydantic import ValidationError

from vsm.analytics.engine import analyze
from vsm.domain.model import EdgeType, ModelGraph, NodeType
from vsm.domain.quantities import Calendar, Duration
from vsm.domain.valuestream import ValueStream

ROOT = pathlib.Path(__file__).resolve().parents[2]


def rich_model() -> dict:
    return {
        "calendar": {"hours_per_day": 7.5, "days_per_week": 5},
        "functions": [{"id": "ops", "name": "Operations"}],
        "nodes": [
            {"id": "cust", "type": "Customer", "name": "Customer"},
            {"id": "sup", "type": "ExternalParty", "name": "Supplier"},
            {"id": "erp", "type": "InformationSystem", "name": "ERP"},
            {"id": "note", "type": "Annotation", "name": "Standard work", "kind": "Improvement",
             "targets": ["p1"]},
            activity("p1", "Receive goods", 2, 30, 90, fn="ops", location="Dock 1",
                     unit_of_work="pallet", resource_count=3, split_mode="All"),
            activity("p2", "Inspect goods", 1, 20, 95, performed_by="sup"),
            activity("p3", "Register goods", 1, 10, 99),
            activity("p4", "Store goods", 1, 15, 98, join_mode="All"),
            activity("s1", "Open pallet", 1, 5, 99, level=2),
            activity("t1", "Cut wrapping", 1, 2, 99, level=3),
        ],
        "edges": [
            flow("w0", "cust", "p1"), flow("w1", "p1", "p2"), flow("w2", "p1", "p3"),
            flow("w3", "p2", "p4"), flow("w4", "p3", "p4"), flow("w5", "p4", "cust"),
            flow("m1", "sup", "p1", "MaterialFlow",
                 queue={"count": 12, "unit_of_work": "pallet", "observed_on": "2026-12-01",
                        "wait_time": {"value": 3, "unit": "h"}}),
            flow("i1", "erp", "p3", "InformationFlow", medium="Electronic"),
            flow("c1", "p1", "s1", "Contains"), flow("c2", "s1", "t1", "Contains"),
        ],
    }


def test_AC_M1_every_node_type_and_edge_type_with_attributes():
    m = ModelGraph.model_validate(rich_model())
    assert {n.type for n in m.nodes} == set(NodeType)
    assert {e.type for e in m.edges} == set(EdgeType)
    p1 = m.node("p1")
    assert (p1.location, p1.unit_of_work, p1.resource_count) == ("Dock 1", "pallet", 3)
    assert m.node("note").targets == ["p1"]
    assert m.node("p2").performed_by == "sup"


def test_AC_M2_flow_types_are_distinct_and_survive_storage(client):
    document = {"format": "vsm-model", "format_version": 1, "name": "Receiving",
                "value_stream": {"name": "Receiving", "request": "Delivery", "deliverable":
                                 "Stored goods", "customer": "Warehouse"},
                "graph": rich_model()}
    ver = client.post("/api/import", json=document).json()["version_id"]
    edges = {e["id"]: e["type"] for e in client.get(f"/api/versions/{ver}").json()["graph"]["edges"]}
    assert (edges["w1"], edges["m1"], edges["i1"]) == ("WorkFlow", "MaterialFlow", "InformationFlow")


def test_AC_M3_an_activity_contains_a_lower_level_model_two_levels_deep():
    m = ModelGraph.model_validate(rich_model())
    assert [a.id for a in m.children_of("p1")] == ["s1"]
    assert [a.id for a in m.children_of("s1")] == ["t1"]
    assert m.node("t1").level == 3 and m.parent_of("t1") == "s1"


def test_AC_M4_sequential_parallel_branching_and_converging_structures():
    parallel = ModelGraph.model_validate(rich_model())
    assert analyze(parallel).structure == "graph"
    data = rich_model()
    for n in data["nodes"]:
        if n["id"] == "p1":
            n["split_mode"] = "OneOf"
        if n["id"] == "p4":
            n["join_mode"] = "Any"
    for e in data["edges"]:
        if e["id"] in ("w1", "w2"):
            e["share"] = 0.5
    assert analyze(ModelGraph.model_validate(data)).structure == "graph"
    serial = {**rich_model()}
    serial["edges"] = [e for e in serial["edges"] if e["id"] not in ("w2", "w4")]
    serial["nodes"] = [n for n in serial["nodes"] if n["id"] != "p3"]
    serial["edges"] = [e for e in serial["edges"] if "p3" not in (e["source"], e["target"])]
    assert analyze(ModelGraph.model_validate(serial)).structure == "serial"


def test_AC_M5_a_queue_records_count_unit_and_observation_date():
    q = next(e for e in ModelGraph.model_validate(rich_model()).edges if e.id == "m1").queue
    assert (q.count, q.unit_of_work, q.observed_on.isoformat()) == (12, "pallet", "2026-12-01")
    with pytest.raises(ValidationError, match="queue sits on a work or material flow"):
        data = rich_model()
        data["edges"][-3]["queue"] = {"count": 1}
        ModelGraph.model_validate(data)


def test_AC_M7_an_activity_records_its_function_and_a_function_is_not_a_value_stream():
    m = ModelGraph.model_validate(rich_model())
    assert m.node("p1").function_id == "ops"
    data = rich_model()
    data["nodes"][4]["function_id"] = "nowhere"
    with pytest.raises(ValidationError, match="unknown function"):
        ModelGraph.model_validate(data)
    # A function has no request and no deliverable, so it cannot be a value stream [CH1 p.16].
    with pytest.raises(ValidationError):
        ValueStream.model_validate(m.functions[0].model_dump())


def test_AC_M9_the_charter_scope_section_can_be_recorded(client):
    scope = {
        "coverage": "Segment", "parent_value_stream": "Order to cash",
        "included_conditions": ["Existing customer", "Repair", "Non-warranty"],
        "excluded_conditions": ["New construction"], "selection_criteria": "Highest volume",
        "demand_rate": {"quantity": 400, "unit_of_work": "service order", "period": "month",
                        "variation": "Erratic"},
        "trigger": {"kind": "CustomerDecision", "description": "Customer requests a repair"},
        "first_step": "Enter order", "last_step": "Invoice customer",
        "boundaries": [{"category": "Financial", "statement": "No spending above 20,000"}],
        "improvement_time_frame_months": 6,
        "target_conditions": [{"metric": "Total lead time", "unit": "day", "direction": "Reduce",
                               "baseline": 20, "target": 10}],
    }
    r = client.post("/api/models", json={"name": "Repair", "value_stream": {
        "name": "Repair", "request": "Repair request", "deliverable": "Repaired unit",
        "customer": "Existing customers"}})
    ver = r.json()["version_id"]
    saved = client.post(f"/api/versions/{ver}/operations",
                        json={"operations": [{"op": "set_scope", "scope": scope}]}).json()["scope"]
    assert saved["target_conditions"][0]["percent_improvement"] == pytest.approx(50)
    for key, value in scope.items():
        if key != "target_conditions":
            assert saved[key] == value or all(saved[key][k] == v for k, v in value.items()) \
                if isinstance(value, dict) else saved[key] == value
    bad = {**scope, "coverage": "Segment", "parent_value_stream": None}
    assert client.post(f"/api/versions/{ver}/operations",
                       json={"operations": [{"op": "set_scope", "scope": bad}]}).status_code == 422


def test_AC_M11_a_version_names_its_calendar_and_durations_carry_their_unit():
    m = ModelGraph.model_validate(rich_model())
    assert m.calendar.hours_per_day == 7.5
    assert Duration(value=1, unit="day").minutes(m.calendar) == 450
    assert Duration(value=1, unit="day").minutes(Calendar()) == 480
    with pytest.raises(ValidationError):
        Duration.model_validate({"value": 3})
    with pytest.raises(ValidationError):
        ModelGraph.model_validate({"nodes": [{"id": "a", "type": "Activity", "lead_time": 3}]})


def test_AC_M16_an_activity_records_a_location():
    assert ModelGraph.model_validate(rich_model()).node("p1").location == "Dock 1"


# ---- foundation ------------------------------------------------------------------

def test_AC_F1_AC_F2_AC_P6_module_boundaries_hold():
    """Runs the import contracts of pyproject.toml: layers, no web/db/AI in the core,
    and database access only in the persistence module."""
    tool = pathlib.Path(sys.executable).with_name("lint-imports.exe")
    if not tool.exists():
        tool = pathlib.Path(sys.executable).with_name("lint-imports")
    result = subprocess.run([str(tool)], cwd=ROOT / "backend", capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 kept, 0 broken" in result.stdout


AI_LIBRARIES = re.compile(r"\b(anthropic|openai|langchain|langgraph|llama|cohere|mistralai)\b", re.I)


def test_AC_F5_no_ai_provider_library_or_key_is_present():
    backend = (ROOT / "backend/pyproject.toml").read_text(encoding="utf-8")
    declared = backend[: backend.index("[tool.importlinter]")]  # the contracts name them to forbid them
    assert not AI_LIBRARIES.search(declared)
    assert not AI_LIBRARIES.search((ROOT / "backend/uv.lock").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    names = " ".join([*package["dependencies"], *package["devDependencies"]])
    assert not AI_LIBRARIES.search(names)
    for source in (ROOT / "backend/src").rglob("*.py"):
        assert "API_KEY" not in source.read_text(encoding="utf-8"), source


def test_AC_F7_versions_and_dependencies_are_pinned():
    assert (ROOT / "backend/.python-version").read_text(encoding="utf-8").strip() == "3.13"
    assert (ROOT / "backend/uv.lock").exists()
    assert (ROOT / "frontend/package-lock.json").exists()
    assert (ROOT / "frontend/.nvmrc").read_text(encoding="utf-8").strip().startswith("24")


def test_AC_D4_the_api_covers_every_operation(client):
    paths = client.app.openapi()["paths"]
    for path in ("/api/models", "/api/versions/{version_id}", "/api/versions/{version_id}/operations",
                 "/api/versions/{version_id}/publish", "/api/versions/{version_id}/draft",
                 "/api/versions/{version_id}/export", "/api/import",
                 "/api/models/{model_id}/view-state/{view}",
                 "/api/models/{model_id}/acknowledgements", "/api/audit", "/api/rules"):
        assert path in paths


def test_AC_D5_AC_D6_extension_interfaces_are_defined_and_unused():
    from vsm.integration.connectors import DataConnector, Evidence
    from vsm.modeling.jobs import JobRecord, JobRequest, JobRunner, JobStatus

    assert {"describe", "fetch"} <= set(dir(DataConnector))
    assert {"submit", "get", "cancel"} <= set(dir(JobRunner))
    assert Evidence and JobRecord and JobRequest and JobStatus.QUEUED
    used = [p for p in (ROOT / "backend/src").rglob("*.py")
            if p.name not in ("jobs.py", "connectors.py")
            and re.search(r"JobRunner|DataConnector", p.read_text(encoding="utf-8"))]
    assert used == []  # nothing implements or calls them yet
