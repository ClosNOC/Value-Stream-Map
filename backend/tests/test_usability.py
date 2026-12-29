"""Building and reading a map."""

from __future__ import annotations

import pathlib

import pytest

from vsm.analytics.engine import analyze
from vsm.domain.model import ModelGraph
from vsm.domain.valuestream import CharterScope
from vsm.analytics.necessary import longest, without_each
from vsm.analytics.targets import stream_targets
from vsm.projections.insights import insights
from vsm.projections.presentation import hundred, overview, presentation, say
from vsm.projections.views import conventional_map

ROOT = pathlib.Path(__file__).parents[2]
VS = {"name": "Orders", "request": "An order", "deliverable": "The goods", "customer": "Retailers"}


def test_AC_H1_a_new_map_can_start_with_its_customer_on_it(client):
    def nodes(**extra):
        r = client.post("/api/models", json={"name": "Orders", "value_stream": VS, **extra})
        assert r.status_code == 201, r.text
        b = client.get(f"/api/versions/{r.json()['version_id']}").json()
        return b["graph"]["nodes"], b["graph"]["title_block"]["organization"]

    placed, organization = nodes(place_customer=True, organization="Acme")
    assert [(n["type"], n["name"]) for n in placed] == [("Customer", "Retailers")]
    assert organization == "Acme"
    assert nodes() == ([], None)


def _bar(graph: ModelGraph) -> dict:
    return conventional_map(graph, analyze(graph, None))["time_bar"]


def test_AC_H8_nothing_is_explained_when_the_totals_agree():
    from fixtures import five_steps

    assert _bar(five_steps())["versus_end_to_end"] is None


# ---- where the time goes (MetricDictionary section 8.9) -------------------------------

def _story(doc: dict) -> dict:
    graph = ModelGraph.model_validate(doc["graph"])
    scope = CharterScope.model_validate(doc["scope"]) if doc.get("scope") else None
    return conventional_map(graph, analyze(graph, scope), scope)["time_story"]


def test_AC_H10_a_loop_still_lists_the_steps():
    def step(i):
        return {"id": i, "type": "Activity", "name": i, "lead_time": {"value": 1, "unit": "h"}}

    s = _story({"graph": {"nodes": [step("a"), step("b")], "edges": [
        {"id": "1", "type": "WorkFlow", "source": "a", "target": "b"},
        {"id": "2", "type": "WorkFlow", "source": "b", "target": "a"}]}})
    assert s["state"] == "looped" and s["total"] is None and len(s["rows"]) == 2


# ---- time that has to stay, levers, and the steps inside (sections 8.10 to 8.12) ------

def _parts(doc: dict):
    graph = ModelGraph.model_validate(doc["graph"])
    scope = CharterScope.model_validate(doc["scope"]) if doc.get("scope") else None
    result = analyze(graph, scope)
    return graph, scope, result


def _node(doc: dict, name: str) -> dict:
    return next(n for n in doc["graph"]["nodes"] if n["name"] == name)


def test_AC_H16_a_wait_inside_holds_items_side_by_side_and_what_cannot_be_drawn_says_why():
    def step(i, **k):
        return {"id": i, "type": "Activity", "name": i, "level": 2, **k}

    def t(v, u="min"):
        return {"value": v, "unit": u}

    nodes = [{"id": "p", "type": "Activity", "name": "p"},
             step("cut", process_time=t(10)), step("wait", lead_time=t(60), process_time=t(0))]
    edges = [{"id": f"c{i}", "type": "Contains", "source": "p", "target": n}
             for i, n in enumerate(("cut", "wait"))]
    doc = {"graph": {"nodes": nodes, "edges": edges}}
    graph, _, result = _parts(doc)
    inside = insights(graph, result)["inside"][0]
    assert inside["in_listed_order"]
    assert [r["total"] for r in inside["runs"]] == ["70 min", "90 min", "110 min"]
    edges += [{"id": "1", "type": "WorkFlow", "source": "cut", "target": "wait"},
              {"id": "2", "type": "WorkFlow", "source": "wait", "target": "cut"}]
    graph, _, result = _parts(doc)
    assert "loop" in insights(graph, result)["inside"][0]["reason"]


def test_AC_H15_the_way_around_a_step_matches_leaving_it_out():
    import random
    rng = random.Random(7)
    for _ in range(300):
        n = rng.randint(1, 9)
        order = [(str(i), [str(j) for j in range(i) if rng.random() < 0.35]) for i in range(n)]
        weight = {str(i): float(rng.randint(0, 9)) for i in range(n)}
        found = without_each(order, weight)
        for i in weight:
            # Every way through, written out one by one.
            after = {k: [m for m, p in order if k in p] for k, _ in order}

            def ways(k, seen):
                return [[*seen, k]] if not after[k] else [
                    w for m in after[k] for w in ways(m, [*seen, k])]

            every = [w for k, p in order if not p for w in ways(k, [])]
            assert found[i] == max((sum(weight[k] for k in w) for w in every if i not in w),
                                   default=0.0)
            assert max(sum(weight[k] for k in w) for w in every) == longest(order, weight)[0]


# ---- the map as a short talk (section 8.13) --------------------------------------------

def _talk(doc: dict) -> dict:
    graph, scope, result = _parts(doc)
    return presentation(graph, result, scope)


def test_AC_H17_a_long_route_is_drawn_with_few_stops():
    ids = [f"s{n}" for n in range(30)]
    t = _talk({"graph": {
        "nodes": [{"id": i, "type": "Activity", "name": i, "lead_time": {"value": 1 + n % 7, "unit": "h"}}
                  for n, i in enumerate(ids)],
        "edges": [{"id": f"e{n}", "type": "WorkFlow", "source": a, "target": b}
                  for n, (a, b) in enumerate(zip(ids, ids[1:], strict=False))]}})
    assert len(t["stops"]) <= 17
    assert [i for s in t["stops"] for i in s["steps"]] == ids
    assert sum(s["share"] for s in t["stops"]) == pytest.approx(100)


def test_AC_H17_squares_and_spoken_durations():
    from vsm.domain.quantities import Calendar, TimeUnit

    assert hundred([1, 1, 1]) == [34, 33, 33]
    assert hundred([0.0]) == [0]
    cal = Calendar()
    assert say(60, TimeUnit.HOUR, cal) == "1 hour"
    assert say(75, TimeUnit.HOUR, cal) == "about 1.3 hours"
    assert say(30, TimeUnit.HOUR, cal) == "30 minutes"
    assert say(0.2, TimeUnit.HOUR, cal) == "less than a minute"
    assert say(0, TimeUnit.HOUR, cal) == "0 minutes"


# ---- the whole map as one picture (section 8.14) ----------------------------------------

def _overview(doc: dict) -> dict:
    graph, scope, result = _parts(doc)
    return overview(graph, result, scope)


def test_AC_H18_steps_inside_steps_inside_steps_and_loops_are_all_there():
    def step(i, level, **k):
        return {"id": i, "type": "Activity", "name": i, "level": level, **k}

    nodes = [step("a", 1), step("b", 2), step("c", 3, process_time={"value": 5, "unit": "min"}), step("d", 3)]
    edges = [{"id": f"c{n}", "type": "Contains", "source": p, "target": k}
             for n, (p, k) in enumerate((("a", "b"), ("b", "c"), ("b", "d")))]
    levels = _overview({"graph": {"nodes": nodes, "edges": edges}})["levels"]
    assert set(levels) == {"", "a", "b"}
    assert [s["name"] for s in levels["b"]["steps"]] == ["c", "d"] and levels["b"]["missing"] == 1
    edges += [{"id": "1", "type": "WorkFlow", "source": "c", "target": "d"},
              {"id": "2", "type": "WorkFlow", "source": "d", "target": "c"}]
    looped = _overview({"graph": {"nodes": nodes, "edges": edges}})["levels"]["b"]
    assert looped["looped"] and len(looped["steps"]) == 2
    empty = _overview({"graph": {}})
    assert empty["levels"][""]["steps"] == [] and empty["total"] is None


# ---- value-added time building up (section 8.15) ----------------------------------------


# ---- one answer about where to start (sections 8.11, 8.17) ------------------------------

def _time(v, u="h"):
    return {"value": v, "unit": u}


def test_AC_H15_when_everything_is_done_the_longest_branch_counts():
    def step(i, hours, **k):
        return {"id": i, "type": "Activity", "name": i, "lead_time": _time(hours), **k}

    flows = [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")]
    graph, _, result = _parts({"graph": {
        "nodes": [step("a", 1, split_mode="All"), step("b", 10), step("c", 8), step("d", 1, join_mode="All")],
        "edges": [{"id": f"{s}{t}", "type": "WorkFlow", "source": s, "target": t} for s, t in flows]}})
    found = insights(graph, result)
    assert not found["average"] and found["total"] == "12 h"
    # Half of b is 5 h, but then c takes over after 2 h.
    assert (found["levers"][0]["name"], found["levers"][0]["saves"]) == ("b", "2 h")
    assert found["levers"][0]["limited"]
    assert [x["name"] for x in found["no_effect"]] == ["c"]


def test_AC_H15_averaging_over_runs_of_steps_matches_the_whole_map():
    import random

    from vsm.analytics.levers import Whole
    from vsm.analytics.reduction import Agg, reduce_scope
    rng = random.Random(11)
    compared = 0
    for _ in range(60):
        nodes, edges = [], []

        def add(before, nodes=nodes, edges=edges, share=None, **k):
            i = f"s{len(nodes)}"
            nodes.append({"id": i, "type": "Activity", "name": i,
                          "lead_time": _time(rng.randint(1, 9)), **k})
            for b in before:
                edges.append({"id": f"{b}-{i}", "type": "WorkFlow", "source": b, "target": i,
                              "share": share})
            return i

        ends = [add([])]
        for _ in range(rng.randint(1, 3)):
            for _ in range(rng.randint(0, 3)):
                ends = [add(ends)]
            one = rng.random() < 0.7
            at = add(ends, split_mode="OneOf" if one else "All")
            share = rng.choice([0.2, 0.5, 0.7])
            ends = []
            for part in (share, 1 - share):
                branch = add([at], share=part if one else None)
                for _ in range(rng.randint(0, 3)):
                    branch = add([branch])
                ends.append(branch)
            ends = [add(ends, join_mode="Any" if one else "All")]
        graph, _, result = _parts({"graph": {"nodes": nodes, "edges": edges}})
        whole = Whole(graph, result, None)
        assert whole.average is any(n.get("split_mode") == "OneOf" for n in nodes)
        if not whole.average:
            continue
        compared += 1
        for lever in whole.levers():
            leaves = {i: Agg(v - (lever.open / 2 if i == lever.activity_id else 0), 0, 0, 1)
                      for i, v in whole.known.items()}
            full = reduce_scope(graph, whole.acts, leaves).agg.lead
            assert whole.total - lever.saved == pytest.approx(full)
    assert compared > 30


def test_AC_A11_a_long_map_with_routes_stays_quick():
    import time

    from vsm.analytics.levers import Whole
    nodes = [{"id": f"a{i}", "type": "Activity", "name": f"a{i}", "lead_time": _time(1 + i % 7)}
             for i in range(199)]
    nodes[100]["split_mode"], nodes[102]["join_mode"] = "OneOf", "Any"
    edges = [{"id": f"e{i}", "type": "WorkFlow", "source": f"a{i}", "target": f"a{i + 1}"}
             for i in range(198)]
    edges[100]["share"] = 0.6
    edges.append({"id": "x", "type": "WorkFlow", "source": "a100", "target": "a102", "share": 0.4})
    graph, _, result = _parts({"graph": {"nodes": nodes, "edges": edges}})
    timings = []
    for _ in range(5):
        start = time.perf_counter()
        whole = Whole(graph, result, None)
        assert whole.average and whole.levers()
        timings.append(time.perf_counter() - start)
    assert sorted(timings)[2] < 0.1, timings


# ---- after the second review ------------------------------------------------

def _route(times: list[tuple[str, float | None]], shares: tuple[float, float] = (0.1, 0.9)) -> dict:
    """a, then b or c by share, then d."""
    nodes = [{"id": i, "type": "Activity", "name": i, **({"lead_time": _time(t)} if t else {})}
             for i, t in times]
    nodes[0]["split_mode"], nodes[3]["join_mode"] = "OneOf", "Any"
    edges = [{"id": f"{s}{t}", "type": "WorkFlow", "source": s, "target": t, "share": w}
             for s, t, w in (("a", "b", shares[0]), ("a", "c", shares[1]), ("b", "d", None), ("c", "d", None))]
    return {"graph": {"nodes": nodes, "edges": edges}}


def _start(doc: dict) -> dict:
    from vsm.projections.start import starting_points
    graph, scope, result = _parts(doc)
    return starting_points(stream_targets(graph, scope, result), insights(graph, result, scope), graph)


def test_AC_H24_work_that_adds_value_is_never_offered_as_time_to_cut():
    doc = _route([("a", 4), ("b", 6), ("c", 2), ("d", 1)])
    for n in doc["graph"]["nodes"]:
        n["process_time"] = _time(1)
    a, b, c, d = doc["graph"]["nodes"]
    d["value_time"] = {}  # all of it: nothing of this step is left to cut
    a["value_time"] = {}  # 1 of 4 h
    graph, _, result = _parts(doc)
    found = insights(graph, result)
    levers = {x["name"]: x for x in found["levers"]}
    assert "d" not in levers and levers["a"]["open"] == "3 h" and levers["a"]["saves"] == "1.5 h"
    assert [(p["kind"], p["time"]) for p in _talk(doc)["parts"]] == [("value", "2 hours"), ("open", "9 hours")]
    # Part of a step has to stay, and the rest adds value: again nothing is left.
    a["fixed_time"] = {"time": _time(3)}
    assert "a" not in [x["name"] for x in insights(*(lambda p: (p[0], p[2]))(_parts(doc)))["levers"]]


def test_AC_H21_missing_times_are_said_beside_the_answer():
    doc = _route([("a", 2), ("b", 10), ("c", None), ("d", 1)])
    assert "1 step has no time yet, so this can change." in _start(doc)["unsure"]
    assert insights(*(lambda p: (p[0], p[2]))(_parts(doc)))["at_least"]
