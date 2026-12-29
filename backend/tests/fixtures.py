"""Reference models used across the tests.

Every map here is made up for the tests, with numbers that can be checked by hand
(MetricDictionary.md sections 5 and 9).
"""

from __future__ import annotations

from vsm.domain.model import ModelGraph


def _dur(value: float, unit: str) -> dict:
    return {"value": value, "unit": unit}


def activity(aid: str, name: str, lt, pt, pca, *, lt_unit="day", fn=None, **extra) -> dict:
    return {
        "id": aid, "type": "Activity", "name": name, "function_id": fn,
        "lead_time": _dur(lt, lt_unit) if lt is not None else None,
        "process_time": _dur(pt, "min") if pt is not None else None,
        "percent_complete_accurate": {"percent": pca} if pca is not None else None,
        **extra,
    }


def flow(eid: str, source: str, target: str, kind: str = "WorkFlow", **extra) -> dict:
    return {"id": eid, "type": kind, "source": source, "target": target, **extra}


def serial(activities: list[dict], *, hours_per_day: float = 8.0, extra_nodes=(), extra_edges=(),
           functions=()) -> ModelGraph:
    """Customer -> a1 -> ... -> an -> customer."""
    ids = [a["id"] for a in activities]
    edges = [flow("e-req", "cust", ids[0])]
    edges += [flow(f"e-{a}-{b}", a, b) for a, b in zip(ids, ids[1:])]
    edges += [flow("e-del", ids[-1], "cust"), *extra_edges]
    return ModelGraph.model_validate({
        "calendar": {"hours_per_day": hours_per_day},
        "functions": list(functions),
        "nodes": [{"id": "cust", "type": "Customer", "name": "Customer"}, *activities,
                  *extra_nodes],
        "edges": edges,
    })


def five_steps() -> ModelGraph:
    fns = [{"id": f"f{c}", "name": f"Function {c}"} for c in "ABCDE"]
    acts = [
        activity("p1", "Step 1", 2, 20, 60, fn="fA", resource_count=2),
        activity("p2", "Step 2", 1, 15, 70, fn="fB", resource_count=4),
        activity("p3", "Step 3", 6, 90, 80, fn="fC", resource_count=6),
        activity("p4", "Step 4", 1.5, 45, 98, fn="fD", resource_count=3),
        activity("p5", "Step 5", 1.5, 30, 96, fn="fE", resource_count=5),
    ]
    m = serial(
        acts, functions=fns,
        extra_nodes=[{"id": "it1", "type": "InformationSystem", "name": "System 1"},
                     {"id": "it2", "type": "InformationSystem", "name": "System 2"}],
        extra_edges=[flow("i1", "p1", "it1", "InformationFlow"),
                     flow("i2", "it1", "p2", "InformationFlow"),
                     flow("i3", "p3", "it2", "InformationFlow"),
                     flow("i4", "it2", "p5", "InformationFlow")])
    data = m.model_dump(mode="json")
    queues = {"e-req": 2, "e-p2-p3": 30, "e-p3-p4": 12}
    for e in data["edges"]:
        if e["id"] in queues:
            e["queue"] = {"count": queues[e["id"]], "unit_of_work": "item"}
    data["title_block"] = {"organization": "Map Co",
                           "value_stream_name": "Test stream"}
    return ModelGraph.model_validate(data)


def three_steps() -> ModelGraph:
    return serial([
        activity("p1", "Step 1", 1.5, 15, 98),
        activity("p2", "Step 2", 1, 60, 90),
        activity("p3", "Step 3", 2, 45, 95),
    ])


def parallel_example() -> ModelGraph:
    """MetricDictionary.md section 9: A -> (B and C in parallel) -> D."""
    return ModelGraph.model_validate({
        "nodes": [
            {"id": "cust", "type": "Customer", "name": "Customer"},
            activity("A", "Open case", 1, 60, 100, split_mode="All"),
            activity("B", "Check credit", 2, 120, 90),
            activity("C", "Check stock", 3, 30, 80),
            activity("D", "Confirm order", 1, 60, 100, join_mode="All"),
        ],
        "edges": [flow("r", "cust", "A"), flow("ab", "A", "B"), flow("ac", "A", "C"),
                  flow("bd", "B", "D"), flow("cd", "C", "D"), flow("d", "D", "cust")],
    })
