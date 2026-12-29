"""Rule catalogue, rule checks and structural invariants.

Each test is named by the rule or invariant it exercises (AC-Q2).
"""

from __future__ import annotations

import pytest
from fixtures import activity, five_steps, flow, parallel_example, serial
from pydantic import ValidationError

from vsm.analytics.checks import CHECKS, looks_like_verb_noun
from vsm.analytics.engine import analyze
from vsm.domain.model import ModelGraph
from vsm.domain.quantities import DemandRate, MeasuredDuration, MeasuredPercent, Provenance
from vsm.domain.rules import CATALOGUE, RULES, Rule, Severity, Tag
from vsm.domain.valuestream import CharterScope, TargetCondition, ValueStream, percent_improvement


def fired(model, scope=None) -> dict[str, list]:
    out: dict[str, list] = {}
    for i in analyze(model, scope).issues:
        out.setdefault(i.rule_id, []).append(i)
    return out


def rebuild(model: ModelGraph, **changes) -> ModelGraph:
    return ModelGraph.model_validate({**model.model_dump(mode="json"), **changes})


# ---- catalogue (AC-I8) ---------------------------------------------------

def test_AC_I8_every_rule_has_a_tag_and_S_or_F_rules_have_a_citation():
    for r in CATALOGUE:
        assert r.tag in Tag
        if r.tag in (Tag.S, Tag.F):
            assert r.citation


def test_AC_I8_a_rule_without_citation_cannot_be_declared():
    with pytest.raises(ValueError):
        Rule("Z1", "x", Severity.WARNING, Tag.S, None, "nowhere")


def test_AC_I8_every_rule_has_a_check_and_every_check_a_rule():
    assert set(CHECKS) == set(RULES)


def test_five_steps_raises_no_issues():
    assert set(fired(five_steps())) == set()


# ---- AC-I3 ---------------------------------------------------------------

def test_AC_I3_B1_process_time_greater_than_lead_time():
    m = serial([activity("p1", "Enter order", 1, 600, 90)])
    assert fired(m)["B1"][0].entity_ids == ["p1"]


def test_AC_I3_percent_complete_accurate_outside_range_is_rejected():
    with pytest.raises(ValidationError):
        MeasuredPercent(percent=101)
    with pytest.raises(ValidationError):
        MeasuredPercent(percent=-1)


def test_AC_I3_AC_M6_G4_activity_with_no_path_to_the_customer():
    m = five_steps()
    data = m.model_dump(mode="json")
    data["nodes"].append(activity("orphan", "File report", 1, 10, 90))
    assert fired(ModelGraph.model_validate(data))["G4"][0].entity_ids == ["orphan"]


def test_AC_I3_AC_M6_G9_parallel_split_with_no_join():
    data = parallel_example().model_dump(mode="json")
    for n in data["nodes"]:
        if n["id"] == "D":
            n["join_mode"] = None
    assert fired(ModelGraph.model_validate(data))["G9"][0].entity_ids == ["A"]
    assert "G9" not in fired(parallel_example())


def test_AC_I3_AC_M6_G6_branch_shares_not_summing_to_one():
    m = ModelGraph.model_validate({
        "nodes": [{"id": "cust", "type": "Customer"},
                  activity("A", "Open case", 1, 10, 90, split_mode="OneOf"),
                  activity("B", "Handle standard case", 1, 10, 90),
                  activity("C", "Handle complex case", 1, 10, 90)],
        "edges": [flow("r", "cust", "A"), flow("ab", "A", "B", share=0.5),
                  flow("ac", "A", "C", share=0.3), flow("b", "B", "cust"),
                  flow("c", "C", "cust")],
    })
    assert "G6" in fired(m)


def test_G11_several_outgoing_flows_and_no_split_mode():
    data = parallel_example().model_dump(mode="json")
    for n in data["nodes"]:
        if n["id"] == "A":
            n["split_mode"] = None
    m = ModelGraph.model_validate(data)
    assert fired(m)["G11"][0].entity_ids == ["A"]
    assert analyze(m).structure == "notComputable"


def test_AC_M6_G5_cycle_needs_a_rework_edge():
    acts = [activity("p1", "Enter order", 1, 10, 90), activity("p2", "Review order", 1, 10, 90)]
    looped = serial(acts, extra_edges=[flow("back", "p2", "p1")])
    assert fired(looped)["G5"][0].severity == "error"
    marked = serial(acts, extra_edges=[flow("back", "p2", "p1", is_rework=True)])
    assert "G5" not in fired(marked)
    assert analyze(marked).rework_present


# ---- AC-I4 ---------------------------------------------------------------

def test_AC_I4_M1_map_without_information_flow():
    m = serial([activity("p1", "Enter order", 1, 10, 90)])
    assert fired(m)["M1"][0].citation == "[CH1 p.5, p.11]"
    assert "M1" not in fired(five_steps())


def test_AC_I4_M3_activity_lacking_metrics():
    m = serial([activity("p1", "Enter order", 1, None, None)])
    issue = fired(m)["M3"][0]
    assert issue.entity_ids == ["p1"] and "process time" in issue.message


def test_AC_I4_M4_block_count_threshold():
    acts = [activity(f"p{i}", "Enter order", 1, 10, 90) for i in range(4)]
    m = rebuild(serial(acts), settings={"block_count_warning_threshold": 4})
    assert "M4" in fired(m)
    assert "M4" not in fired(serial(acts))


@pytest.mark.parametrize("name,ok", [
    ("Enter order", True), ("Register patient", True), ("Pick shop order", True),
    ("Order entry", False), ("Patient registration", False), ("Invoice approval", False),
    ("Weekly review", False), ("Inventory", False),
])
def test_AC_I4_S3_verb_plus_noun_names(name, ok):
    assert looks_like_verb_noun(name) is ok


def test_AC_I4_S3_is_a_warning_with_its_citation():
    issue = fired(serial([activity("p1", "Order entry", 1, 10, 90)]))["S3"][0]
    assert (issue.severity, issue.tag, issue.citation) == ("warning", "S", "[CH2 p.7]")


# ---- AC-I5, AC-I6 ----------------------------------------------------------

def test_AC_I5_AC_M6_G3_S1_fence_posts_must_match_the_charter():
    m = serial([activity("p1", "Enter order", 1, 10, 90),
                activity("p2", "Ship order", 1, 10, 90)])
    ok = CharterScope(first_step="enter order", last_step="Ship order")
    assert "S1" not in fired(m, ok)
    moved = CharterScope(first_step="Quote order", last_step="Collect payment")
    assert len(fired(m, moved)["S1"]) == 2


def test_AC_I6_D1_title_block_demand_differs_from_charter():
    rate = {"quantity": 400, "unit_of_work": "order", "period": "month"}
    m = rebuild(serial([activity("p1", "Enter order", 1, 10, 90)]),
                title_block={"demand_rate": rate})
    assert "D1" not in fired(m, CharterScope(demand_rate=rate))
    assert "D1" in fired(m, CharterScope(demand_rate={**rate, "quantity": 500}))


# ---- structural invariants (AC-M6) ------------------------------------------

def base_nodes():
    return [{"id": "cust", "type": "Customer"}, activity("p1", "Enter order", 1, 10, 90),
            activity("p2", "Ship order", 1, 10, 90)]


def test_AC_M6_G1_edge_to_a_missing_node_is_rejected():
    with pytest.raises(ValidationError, match="does not exist"):
        ModelGraph.model_validate({"nodes": base_nodes(), "edges": [flow("e", "p1", "ghost")]})


def test_AC_M6_G1_flow_between_levels_is_rejected():
    nodes = [*base_nodes(), activity("s1", "Key order", 1, 5, 90, level=2)]
    with pytest.raises(ValidationError, match="same level"):
        ModelGraph.model_validate({"nodes": nodes, "edges": [
            flow("c", "p1", "s1", "Contains"), flow("x", "p2", "s1")]})


def test_AC_M6_G7_two_parents_are_rejected():
    nodes = [*base_nodes(), activity("s1", "Key order", 1, 5, 90, level=2)]
    with pytest.raises(ValidationError, match="more than one parent"):
        ModelGraph.model_validate({"nodes": nodes, "edges": [
            flow("c1", "p1", "s1", "Contains"), flow("c2", "p2", "s1", "Contains")]})


def test_AC_M6_G7_lower_level_activity_needs_a_parent():
    with pytest.raises(ValidationError, match="no parent"):
        ModelGraph.model_validate(
            {"nodes": [*base_nodes(), activity("s1", "Key order", 1, 5, 90, level=2)]})


def test_AC_M6_G2_M2_exactly_one_customer():
    two = ModelGraph.model_validate(
        {"nodes": [*base_nodes(), {"id": "c2", "type": "Customer"}], "edges": []})
    assert fired(two)["M2"][0].severity == "error"


def test_AC_M6_G8_child_model_without_entry_or_exit():
    nodes = [*base_nodes(), activity("s1", "Key order", 1, 5, 90, level=2),
             activity("s2", "Check order", 1, 5, 90, level=2)]
    m = ModelGraph.model_validate({"nodes": nodes, "edges": [
        flow("c1", "p1", "s1", "Contains"), flow("c2", "p1", "s2", "Contains"),
        flow("a", "s1", "s2"), flow("b", "s2", "s1", is_rework=False)]})
    f = fired(m)
    assert "G8" in f and "G5" in f


def test_AC_M15_G10_units_of_work_without_conversion():
    nodes = [{"id": "cust", "type": "Customer"},
             activity("p1", "Pack product", 1, 10, 90, unit_of_work="lot"),
             activity("p2", "Ship load", 1, 10, 90, unit_of_work="load")]
    edges = [flow("r", "cust", "p1"), flow("e", "p1", "p2"), flow("d", "p2", "cust")]
    m = ModelGraph.model_validate({"nodes": nodes, "edges": edges})
    assert "G10" in fired(m)
    converted = rebuild(m, unit_conversions=[{"from_unit": "lot", "to_unit": "load", "factor": 0.5}])
    assert "G10" not in fired(converted)


def test_H1_entered_metrics_disagree_with_rollup():
    nodes = [{"id": "cust", "type": "Customer"}, activity("P", "Receive product", 9, 30, 90),
             activity("s1", "Unload product", 1, 30, 90, level=2)]
    m = ModelGraph.model_validate({"nodes": nodes, "edges": [
        flow("r", "cust", "P"), flow("d", "P", "cust"), flow("c", "P", "s1", "Contains")]})
    assert "lead time" in fired(m)["H1"][0].message


# ---- value types and charter scope (AC-M8 to AC-M16) -------------------------

def test_AC_M8_value_stream_needs_request_and_deliverable():
    ValueStream(name="Order fulfilment", request="Order", deliverable="Delivered order",
                customer="Retail customers")
    with pytest.raises(ValidationError):
        ValueStream(name="Finance department", request="", deliverable="", customer="x")


def test_AC_M10_demand_rate_needs_unit_of_work_and_period():
    with pytest.raises(ValidationError):
        DemandRate(quantity=400, unit_of_work="", period="month")
    with pytest.raises(ValidationError):
        DemandRate.model_validate({"quantity": 400, "unit_of_work": "order"})


def test_AC_M12_derived_value_names_its_inputs():
    with pytest.raises(ValidationError):
        Provenance(source="Derived")
    assert Provenance(source="Derived", derived_from=["team hours", "demand"]).derived_from


def test_AC_M13_range_brackets_the_typical_value():
    MeasuredDuration(value=18, unit="min", minimum=10, maximum=20)
    with pytest.raises(ValidationError):
        MeasuredDuration(value=18, unit="min", minimum=19)


def test_AC_M14_queue_wait_time_is_not_added_to_totals():
    m = serial([activity("p1", "Enter order", 1, 10, 90), activity("p2", "Ship order", 1, 10, 90)])
    data = m.model_dump(mode="json")
    for e in data["edges"]:
        if e["id"] == "e-p1-p2":
            e["queue"] = {"wait_time": {"value": 3, "unit": "day"}, "unit_of_work": "trailer"}
    a = analyze(ModelGraph.model_validate(data))
    assert next(x for x in a.source_metrics if x.id == "TOTAL_LT").value == pytest.approx(2)


def test_target_condition_percentage_examples_from_the_source():
    # [CH2 p.9]
    assert percent_improvement(5, 15) == pytest.approx(200)
    assert percent_improvement(4, 2) == pytest.approx(50)
    assert percent_improvement(52, 50) < 4


def test_T1_T2_target_condition_consistency():
    t = TargetCondition(metric="Total lead time", unit="day", direction="Reduce",
                        baseline=9.5, target=3.5)
    assert t.percent_improvement == pytest.approx(63.157894)
    TargetCondition(metric="Total lead time", unit="day", direction="Reduce",
                    percent_improvement=50)
    with pytest.raises(ValidationError):
        TargetCondition(metric="Total lead time", unit="day", direction="Reduce")
    with pytest.raises(ValidationError):
        TargetCondition(metric="Total lead time", unit="day", direction="Reduce",
                        baseline=9.5, target=3.5, percent_improvement=10)
