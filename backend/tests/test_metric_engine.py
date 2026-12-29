"""Metric engine against the fixtures of docs/MetricDictionary.md.

Test names carry the acceptance criterion they verify (AC-Q2).
"""

from __future__ import annotations

import pytest
from fixtures import (
    activity,
    five_steps,
    three_steps,
    flow,
    parallel_example,
    serial,
)

from vsm.analytics.engine import analyze
from vsm.analytics.results import ResultKind, ResultState
from vsm.domain.model import ModelGraph


def metric(analysis, mid: str, scope_id: str | None = None):
    pool = analysis.source_metrics + analysis.extension_metrics + analysis.activity_metrics
    return next(m for m in pool if m.id == mid and m.scope_id == scope_id)


def test_AC_A1_five_steps_summary_metrics():
    a = analyze(five_steps())
    assert a.structure == "serial"
    assert metric(a, "TOTAL_LT").display == "12 days"
    assert metric(a, "TOTAL_PT").display == "200 min"
    assert metric(a, "ACTIVITY_RATIO").display == "3.5%"
    assert metric(a, "ROLLED_PCA").display == "31.6%"
    assert metric(a, "ACTIVITY_RATIO").value == pytest.approx(200 / (12 * 480) * 100)
    assert metric(a, "ROLLED_PCA").value == pytest.approx(31.61088)


def test_AC_A2_three_steps_summary_metrics():
    a = analyze(three_steps())
    assert metric(a, "TOTAL_LT").display == "4.5 days"
    assert metric(a, "TOTAL_PT").display == "120 min"
    assert metric(a, "ACTIVITY_RATIO").display == "5.6%"
    assert metric(a, "ROLLED_PCA").display == "83.8%"


def test_AC_A3_parallel_example_graph_derived_values():
    a = analyze(parallel_example())
    assert a.structure == "graph"
    lt = metric(a, "E2E_LT_GRAPH")
    assert lt.graph_derived and lt.tag == "X" and "graph-derived" in lt.label
    assert lt.display == "5 days"
    assert metric(a, "WORK_CONTENT_GRAPH").display == "270 min"
    assert metric(a, "ACTIVITY_RATIO_GRAPH").value == pytest.approx(6.25)
    assert metric(a, "ACTIVITY_RATIO_GRAPH").display == "6.3%"
    assert metric(a, "ROLLED_PCA_GRAPH").display == "72.0%"
    # The source formulas are not applied to a non-serial model.
    assert metric(a, "TOTAL_LT").state is ResultState.NOT_COMPUTABLE


def test_AC_A3_branching_section_is_share_weighted():
    m = ModelGraph.model_validate({
        "nodes": [
            {"id": "cust", "type": "Customer"},
            activity("A", "Open case", 1, 60, 100, split_mode="OneOf"),
            activity("B", "Handle standard case", 2, 120, 90),
            activity("C", "Handle complex case", 6, 240, 50),
        ],
        "edges": [flow("r", "cust", "A"), flow("ab", "A", "B", share=0.75),
                  flow("ac", "A", "C", share=0.25), flow("b", "B", "cust"),
                  flow("c", "C", "cust")],
    })
    a = analyze(m)
    assert metric(a, "E2E_LT_GRAPH").value == pytest.approx(1 + 0.75 * 2 + 0.25 * 6)
    assert metric(a, "WORK_CONTENT_GRAPH").value == pytest.approx(60 + 0.75 * 120 + 0.25 * 240)
    assert metric(a, "ROLLED_PCA_GRAPH").value == pytest.approx((0.75 * 0.9 + 0.25 * 0.5) * 100)


def test_AC_A4_graph_rules_equal_source_formulas_on_a_serial_model():
    from vsm.analytics.engine import _Context
    from vsm.analytics.reduction import reduce_scope

    m = five_steps()
    red = reduce_scope(m, m.activities_in_scope(None), _Context(m).leaves)
    assert red.serial
    assert red.agg.lead == pytest.approx(12 * 480)
    assert red.agg.work == pytest.approx(200)
    assert red.agg.critical == pytest.approx(red.agg.work)
    assert red.agg.quality == pytest.approx(0.6 * 0.7 * 0.8 * 0.98 * 0.96)


def test_AC_A5_missing_values_give_incomplete_and_name_the_activity():
    m = serial([activity("p1", "Enter order", 1, 10, 90),
                activity("p2", "Review order", 2, None, None)])
    a = analyze(m)
    assert metric(a, "TOTAL_LT").state is ResultState.VALUE
    for mid in ("TOTAL_PT", "ACTIVITY_RATIO", "ROLLED_PCA"):
        r = metric(a, mid)
        assert r.state is ResultState.INCOMPLETE and r.entity_ids == ["p2"] and r.value is None


def test_AC_A5_missing_pca_is_never_treated_as_100_percent():
    m = serial([activity("p1", "Enter order", 1, 10, 90),
                activity("p2", "Review order", 2, 20, None)])
    assert metric(analyze(m), "ROLLED_PCA").state is ResultState.INCOMPLETE


def test_AC_A6_not_well_nested_model_is_not_computable_and_names_activities():
    # A feeds B and C; B feeds D and E; C feeds E only: the sections overlap.
    m = ModelGraph.model_validate({
        "nodes": [
            {"id": "cust", "type": "Customer"},
            activity("A", "Open case", 1, 10, 90, split_mode="All"),
            activity("B", "Check credit", 1, 10, 90, split_mode="All"),
            activity("C", "Check stock", 1, 10, 90),
            activity("D", "Reserve stock", 1, 10, 90),
            activity("E", "Confirm order", 1, 10, 90, join_mode="All"),
            activity("F", "Ship order", 1, 10, 90, join_mode="All"),
        ],
        "edges": [flow("r", "cust", "A"), flow("ab", "A", "B"), flow("ac", "A", "C"),
                  flow("bd", "B", "D"), flow("be", "B", "E"), flow("ce", "C", "E"),
                  flow("df", "D", "F"), flow("ef", "E", "F"), flow("f", "F", "cust")],
    })
    a = analyze(m)
    assert a.structure == "notComputable"
    r = metric(a, "E2E_LT_GRAPH")
    assert r.state is ResultState.NOT_COMPUTABLE and "well nested" in r.reason
    assert r.entity_ids


def test_AC_A7_calendar_changes_activity_ratio_only():
    eight = analyze(five_steps())
    data = five_steps().model_dump(mode="json")
    data["calendar"]["hours_per_day"] = 24
    full = analyze(ModelGraph.model_validate(data))
    for mid in ("TOTAL_LT", "TOTAL_PT", "ROLLED_PCA"):
        assert metric(full, mid).value == pytest.approx(metric(eight, mid).value)
    assert metric(full, "ACTIVITY_RATIO").value == pytest.approx(200 / (12 * 1440) * 100)
    assert metric(full, "ACTIVITY_RATIO").display == "1.2%"


def test_AC_A8_every_calculated_value_has_an_explanation():
    a = analyze(five_steps())
    for r in a.source_metrics + a.extension_metrics + a.activity_metrics:
        assert r.kind is ResultKind.CALCULATED
        assert r.explanation is not None
        assert r.explanation.formula and r.explanation.inputs and r.explanation.assumptions
        assert r.citation or r.tag == "X"
    lt = metric(a, "TOTAL_LT").explanation
    assert [i.entity_id for i in lt.inputs] == ["p1", "p2", "p3", "p4", "p5"]
    assert all(i.kind is ResultKind.OBSERVED for i in lt.inputs)
    assert any("8 hours per day" in s for s in lt.assumptions)


def test_AC_A12_source_and_extension_metrics_are_separate():
    a = analyze(five_steps())
    assert {m.tag for m in a.source_metrics} == {"F"}
    assert {m.tag for m in a.extension_metrics + a.activity_metrics} == {"X"}
    labels = " ".join(m.label for m in a.source_metrics + a.extension_metrics).lower()
    assert "value-added" not in labels and "value added" not in labels


def test_AC_A13_phase_1_extension_metrics():
    a = analyze(five_steps())
    assert metric(a, "NON_PROCESS_TIME", "p3").value == pytest.approx(6 - 90 / 480)
    assert metric(a, "LEAD_TIME_SHARE", "p3").value == pytest.approx(6 / 12 * 100)
    assert metric(a, "TOTAL_QUEUED_ITEMS").value == 44
    assert metric(a, "TOTAL_QUEUED_ITEMS").tag == "X"


def test_AC_A14_calculations_use_unrounded_values():
    r = metric(analyze(five_steps()), "ACTIVITY_RATIO")
    assert r.display == "3.5%" and r.value != 3.5


def test_AC_A15_same_input_same_output():
    assert analyze(five_steps()).model_dump() == analyze(five_steps()).model_dump()


def test_rollup_from_children_replaces_entered_metrics():
    m = ModelGraph.model_validate({
        "nodes": [
            {"id": "cust", "type": "Customer"},
            activity("P", "Receive product", None, None, None,
                     metric_origin="RolledUpFromChildren"),
            activity("s1", "Check in truck", 1, 30, 90, level=2),
            activity("s2", "Unload product", 2, 60, 80, level=2),
        ],
        "edges": [flow("r", "cust", "P"), flow("d", "P", "cust"),
                  flow("c1", "P", "s1", "Contains"), flow("c2", "P", "s2", "Contains"),
                  flow("s", "s1", "s2")],
    })
    a = analyze(m)
    assert metric(a, "TOTAL_LT").value == pytest.approx(3)
    assert metric(a, "TOTAL_PT").value == pytest.approx(90)
    assert metric(a, "ROLLED_PCA").value == pytest.approx(72)
    assert metric(a, "TOTAL_LT").explanation.inputs[0].source == "RolledUpFromChildren"
