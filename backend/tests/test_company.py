"""Step 2A: the company view. Capacity, targets, dependencies, links, backup."""

from __future__ import annotations

import json
import pathlib

import pytest
from fixtures import activity, five_steps, serial

from vsm.analytics.engine import analyze
from vsm.analytics.targets import stream_targets
from vsm.domain.model import ModelGraph
from vsm.domain.valuestream import CharterScope


def activity_metric(analysis, mid, aid):
    return next(m for m in analysis.activity_metrics if m.id == mid and m.scope_id == aid)


# ---- capacity --------------------------------------------------------------------


def test_AC_C1_utilization_converts_periods_with_the_calendar():
    m = serial([activity("p1", "Inspect load", 1, 10, 90,
                         throughput_limit={"quantity": 50, "unit_of_work": "load", "period": "week"})])
    scope = CharterScope(demand_rate={"quantity": 8, "unit_of_work": "load", "period": "day"})
    # 8 a day on a 5-day week is 40 a week, against 50.
    assert activity_metric(analyze(m, scope), "UTILIZATION", "p1").value == pytest.approx(80)


def test_AC_C2_utilization_is_incomplete_without_demand_or_a_unit_conversion():
    limit = {"quantity": 50, "unit_of_work": "pallet", "period": "day"}
    m = serial([activity("p1", "Inspect load", 1, 10, 90, throughput_limit=limit)])
    none = activity_metric(analyze(m), "UTILIZATION", "p1")
    assert none.state.value == "incomplete" and "no demand rate" in none.reason
    scope = CharterScope(demand_rate={"quantity": 8, "unit_of_work": "load", "period": "day"})
    units = activity_metric(analyze(m, scope), "UTILIZATION", "p1")
    assert units.state.value == "incomplete" and "no conversion" in units.reason
    data = m.model_dump(mode="json")
    data["unit_conversions"] = [{"from_unit": "load", "to_unit": "pallet", "factor": 5}]
    ok = activity_metric(analyze(ModelGraph.model_validate(data), scope), "UTILIZATION", "p1")
    assert ok.value == pytest.approx(80)


# ---- targets ---------------------------------------------------------------------


def test_AC_C3_a_well_recorded_map_raises_only_what_its_numbers_show():
    targets = stream_targets(five_steps(), None, analyze(five_steps()))
    assert {t.category for t in targets} == {"delay", "quality"}
    assert targets[0].title.startswith("Step 3: 50.0%")
    assert [t.entity_ids[0] for t in targets if t.category == "quality"] == ["p1", "p2", "p3"]


# ---- company overview, links, backup ---------------------------------------------------

def test_AC_C4_AC_C6_a_company_is_read_linked_and_backed_up(client):
    path = pathlib.Path(__file__).parents[2] / "frontend/e2e/fixtures/test-company.vsm-company.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert client.post("/api/company/import", json=document).status_code == 201
    view = client.get("/api/company", params={"organization": "test co"}).json()
    assert [s["name"] for s in view["streams"]] == ["Stream A", "Stream B"] and len(view["links"]) == 1
    backup = client.get("/api/company/export", params={"organization": "Test Co"}).json()
    assert len(backup["streams"]) == 2 and len(backup["links"]) == 1
    # A file that is wrong in one place is refused whole.
    document["links"].append({"from_key": "a", "to_key": "nowhere", "kind": "Triggers"})
    before = len(client.get("/api/models").json())
    assert client.post("/api/company/import", json=document).status_code == 422
    assert len(client.get("/api/models").json()) == before
