"""API, persistence and versions. Test names carry the acceptance criterion."""

from __future__ import annotations

import time

from fixtures import activity, five_steps, flow

VS = {"name": "Order fulfilment", "request": "Customer order", "deliverable": "Delivered order",
      "customer": "Retail customers"}


def new_model(client, graph=None) -> tuple[str, str]:
    if graph is None:
        r = client.post("/api/models", json={"name": "Test map", "value_stream": VS})
    else:
        r = client.post("/api/import", json={
            "format": "vsm-model", "format_version": 1, "name": "Test map",
            "value_stream": VS, "graph": graph.model_dump(mode="json")})
    assert r.status_code == 201, r.text
    return r.json()["model_id"], r.json()["version_id"]


def ops(client, version_id, *operations):
    return client.post(f"/api/versions/{version_id}/operations", json={"operations": list(operations)})


def summary(bundle) -> dict[str, str]:
    return {m["id"]: m["display"] for m in bundle["analysis"]["source_metrics"]}


def test_AC_P1_a_saved_model_is_restored_unchanged(client):
    _, ver = new_model(client, five_steps())
    b = client.get(f"/api/versions/{ver}").json()
    assert b["graph"] == five_steps().model_dump(mode="json")
    assert summary(b) == {"TOTAL_LT": "12 days", "TOTAL_PT": "200 min",
                          "ACTIVITY_RATIO": "3.5%", "ROLLED_PCA": "31.6%"}


def test_AC_E5_five_steps_can_be_built_through_operations_alone(client):
    _, ver = new_model(client)
    target = five_steps().model_dump(mode="json")
    r = ops(client, ver,
            {"op": "set_header", "functions": target["functions"],
             "title_block": target["title_block"]},
            *({"op": "add_node", "node": n} for n in target["nodes"]),
            *({"op": "add_edge", "edge": e} for e in target["edges"]))
    assert r.status_code == 200, r.text
    assert r.json()["graph"] == target
    assert summary(r.json())["ACTIVITY_RATIO"] == "3.5%"


def test_AC_A10_an_edit_returns_recalculated_metrics(client):
    _, ver = new_model(client, five_steps())
    r = ops(client, ver, {"op": "update_node", "id": "p3",
                          "changes": {"lead_time": {"value": 1, "unit": "day"}}})
    assert summary(r.json())["TOTAL_LT"] == "7 days"
    assert summary(client.get(f"/api/versions/{ver}").json())["TOTAL_LT"] == "7 days"


def test_AC_E4_removing_a_node_removes_its_edges_and_children(client):
    _, ver = new_model(client, five_steps())
    ops(client, ver,
        {"op": "add_node", "node": activity("s1", "Key order", 1, 5, 90, level=2)},
        {"op": "add_edge", "edge": flow("c1", "p3", "s1", "Contains")})
    g = ops(client, ver, {"op": "remove_node", "id": "p3"}).json()["graph"]
    assert {"p3", "s1"}.isdisjoint(n["id"] for n in g["nodes"])
    assert all("p3" not in (e["source"], e["target"]) for e in g["edges"])


def test_invalid_operation_is_rejected_and_nothing_is_saved(client):
    _, ver = new_model(client, five_steps())
    r = ops(client, ver, {"op": "add_edge", "edge": flow("bad", "p1", "ghost")})
    assert r.status_code == 422 and r.json()["detail"]["problems"]
    assert client.get(f"/api/versions/{ver}").json()["graph"] == five_steps().model_dump(mode="json")


def test_AC_P2_a_published_version_rejects_every_modifying_operation(client):
    _, ver = new_model(client, five_steps())
    assert client.post(f"/api/versions/{ver}/publish").json()["version"]["status"] == "published"
    for operation in (
        {"op": "update_node", "id": "p1", "changes": {"name": "Changed"}},
        {"op": "remove_node", "id": "p1"},
        {"op": "add_node", "node": activity("x", "Enter order", 1, 1, 90)},
        {"op": "remove_edge", "id": "e-p1-p2"},
        {"op": "set_header", "calendar": {"hours_per_day": 24}},
        {"op": "set_scope", "scope": None},
    ):
        assert ops(client, ver, operation).status_code == 409
    assert client.post(f"/api/versions/{ver}/publish").status_code == 409
    assert client.get(f"/api/versions/{ver}").json()["graph"] == five_steps().model_dump(mode="json")


def test_AC_P3_editing_a_published_version_creates_a_draft_naming_its_parent(client):
    model_id, ver = new_model(client, five_steps())
    client.post(f"/api/versions/{ver}/publish")
    draft = client.post(f"/api/versions/{ver}/draft").json()["version_id"]
    v = client.get(f"/api/versions/{draft}").json()["version"]
    assert (v["status"], v["parent_id"], v["number"]) == ("draft", ver, 2)
    assert ops(client, draft, {"op": "update_node", "id": "p1",
                               "changes": {"name": "Enter order"}}).status_code == 200
    assert [x["number"] for x in client.get(f"/api/models/{model_id}").json()["versions"]] == [1, 2]


def test_AC_P4_stored_result_names_version_calendar_and_engine_version(client):
    _, ver = new_model(client, five_steps())
    client.post(f"/api/versions/{ver}/publish")
    stored = client.get(f"/api/versions/{ver}/stored-analysis").json()
    assert stored["version_id"] == ver
    assert stored["engine_version"] == stored["result"]["engine_version"] == "0.1.0"
    assert stored["calendar"]["hours_per_day"] == 8
    # AC-A15: recalculating the stored version gives the same results.
    live = client.get(f"/api/versions/{ver}").json()["analysis"]
    for key in ("source_metrics", "extension_metrics", "activity_metrics"):
        assert live[key] == stored["result"][key]


def test_publishing_is_blocked_by_an_error_severity_issue(client):
    _, ver = new_model(client, five_steps())
    ops(client, ver, {"op": "add_node", "node": {"id": "c2", "type": "Customer", "name": "Second"}})
    r = client.post(f"/api/versions/{ver}/publish")
    assert r.status_code == 422 and "exactly one customer" in r.json()["detail"]["problems"][0]


def test_AC_P5_modifying_operations_append_audit_entries(client):
    _, ver = new_model(client, five_steps())
    ops(client, ver, {"op": "update_node", "id": "p1", "changes": {"name": "Enter order"}})
    entries = [e for e in client.get("/api/audit").json() if e["target"] == ver]
    assert entries[0]["operation"] == "edit_version" and entries[0]["user_name"] == "local"
    assert entries[0]["detail"]["operations"][0]["op"] == "update_node"
    # The API offers no way to change or delete an audit entry.
    assert client.delete("/api/audit").status_code == 405
    assert client.put("/api/audit", json={}).status_code == 405


def test_AC_D1_export_then_import_gives_an_identical_version(client):
    _, ver = new_model(client, five_steps())
    document = client.get(f"/api/versions/{ver}/export").json()
    assert (document["format"], document["format_version"]) == ("vsm-model", 1)
    again = client.post("/api/import", json=document).json()["version_id"]
    a, b = (client.get(f"/api/versions/{v}").json() for v in (ver, again))
    assert a["graph"] == b["graph"] and a["scope"] == b["scope"]
    for key in ("source_metrics", "extension_metrics", "activity_metrics"):
        assert a["analysis"][key] == b["analysis"][key]


def test_AC_D2_an_invalid_import_is_rejected_whole_with_its_problems(client):
    before = len(client.get("/api/models").json())
    document = client.get(f"/api/versions/{new_model(client, five_steps())[1]}/export").json()
    before += 1
    document["graph"]["edges"].append(flow("bad", "p1", "ghost"))
    document["graph"]["nodes"][1]["percent_complete_accurate"] = {"percent": 140}
    r = client.post("/api/import", json=document)
    assert r.status_code == 422 and len(r.json()["detail"]["problems"]) >= 1
    assert len(client.get("/api/models").json()) == before


def test_AC_E11_layout_is_not_part_of_the_model_version(client):
    model_id, ver = new_model(client, five_steps())
    first = client.get(f"/api/versions/{ver}/export").json()
    state = {"positions": {"p1": {"x": 40, "y": 300}}, "collapsed": ["p3"]}
    assert client.put(f"/api/models/{model_id}/view-state/topology", json=state).status_code == 204
    assert client.get(f"/api/models/{model_id}/view-state/topology").json() == state
    assert client.get(f"/api/versions/{ver}/export").json() == first


def test_AC_V4_reading_views_changes_nothing(client):
    model_id, ver = new_model(client, five_steps())
    before = client.get(f"/api/versions/{ver}").json()
    assert set(before["views"]) == {"conventional_map", "topology", "insights", "presentation", "overview", "start"}
    after = client.get(f"/api/versions/{ver}").json()
    assert after == before
    assert len(client.get(f"/api/models/{model_id}").json()["versions"]) == 1


def test_AC_V1_conventional_map_projection_of_five_steps(client):
    _, ver = new_model(client, five_steps())
    m = client.get(f"/api/versions/{ver}").json()["views"]["conventional_map"]
    assert m["title_block"]["organization"] == "Map Co"
    assert [c["name"] for c in m["customers"]] == ["Customer"]
    assert [(b["name"], b["function"], b["number"]) for b in m["blocks"]] == [
        (f"Step {i}", f"Function {c}", i + 1) for i, c in enumerate("ABCDE", start=1)]
    assert [(b["lead_time"], b["process_time"], b["percent_complete_accurate"])
            for b in m["blocks"]][2] == ("6 days", "90 min", "80.0%")
    assert sorted(f["queue"]["count_display"] for f in m["flows"] if f["queue"]) == [
        "12 item", "2 item", "30 item"]
    assert [s["name"] for s in m["information_systems"]] == ["System 1", "System 2"]
    assert sum(f["type"] == "InformationFlow" for f in m["flows"]) == 4
    assert [(t["lead_time"], t["process_time"]) for t in m["timeline"]][0] == ("2 days", "20 min")
    assert [s["display"] for s in m["summary"]] == ["12 days", "200 min", "3.5%", "31.6%"]


def test_AC_V2_conventional_map_shows_level_1_only_and_AC_V3_topology_shows_all(client):
    _, ver = new_model(client, five_steps())
    b = ops(client, ver,
            {"op": "add_node", "node": activity("s1", "Key order", 1, 5, 90, level=2)},
            {"op": "add_edge", "edge": flow("c1", "p3", "s1", "Contains")}).json()
    assert "s1" not in [x["id"] for x in b["views"]["conventional_map"]["blocks"]]
    topo = {n["id"]: n for n in b["views"]["topology"]["nodes"]}
    assert topo["s1"]["parent"] == "p3" and topo["p3"]["has_children"]


def test_AC_A8_every_metric_in_the_api_carries_its_explanation(client):
    _, ver = new_model(client, five_steps())
    a = client.get(f"/api/versions/{ver}").json()["analysis"]
    for m in a["source_metrics"] + a["extension_metrics"] + a["activity_metrics"]:
        e = m["explanation"]
        assert e["formula"] and e["inputs"] and e["assumptions"]
        assert m["citation"] or m["tag"] == "X"


def test_AC_I7_a_warning_can_be_acknowledged_with_a_reason(client):
    model_id, ver = new_model(client)
    b = ops(client, ver, {"op": "add_node", "node": {"id": "cust", "type": "Customer"}},
            {"op": "add_node", "node": activity("p1", "Order entry", 1, 10, 90)}).json()
    s3 = next(i for i in b["analysis"]["issues"] if i["rule_id"] == "S3")
    assert s3["acknowledgement"] is None
    body = {"rule_id": "S3", "entity_ids": s3["entity_ids"], "reason": ""}
    assert client.post(f"/api/models/{model_id}/acknowledgements", json=body).status_code == 422
    body["reason"] = "Company standard name"
    assert client.post(f"/api/models/{model_id}/acknowledgements", json=body).status_code == 204
    s3 = next(i for i in client.get(f"/api/versions/{ver}").json()["analysis"]["issues"]
              if i["rule_id"] == "S3")
    assert s3["acknowledgement"]["reason"] == "Company standard name"
    assert s3["acknowledgement"]["user"] == "local"


def test_AC_A11_metrics_return_within_300_ms_for_200_nodes(client):
    nodes = [{"id": "cust", "type": "Customer"}] + [
        activity(f"a{i}", "Enter order", 1, 10, 99) for i in range(199)]
    edges = [flow("r", "cust", "a0")] + [flow(f"e{i}", f"a{i}", f"a{i + 1}") for i in range(198)] \
        + [flow("d", "a198", "cust"), flow("i", "cust", "a0", "InformationFlow")]
    _, ver = new_model(client)
    ops(client, ver, *({"op": "add_node", "node": n} for n in nodes),
        *({"op": "add_edge", "edge": e} for e in edges))
    ops(client, ver, {"op": "set_header", "settings": {"block_count_warning_threshold": 500}})
    timings = []
    for i in range(5):
        start = time.perf_counter()
        r = ops(client, ver, {"op": "update_node", "id": "a100",
                              "changes": {"lead_time": {"value": 2 + i, "unit": "day"}}})
        timings.append(time.perf_counter() - start)
        assert r.status_code == 200
    assert sorted(timings)[len(timings) // 2] < 0.300, timings


def test_rule_catalogue_is_published(client):
    rules = client.get("/api/rules").json()
    assert all(r["tag"] in "SFPX" for r in rules)
    assert all(r["citation"] for r in rules if r["tag"] in "SF")


def test_AC_E12_replace_graph_restores_an_earlier_state(client):
    _, ver = new_model(client, five_steps())
    before = client.get(f"/api/versions/{ver}").json()
    ops(client, ver, {"op": "remove_node", "id": "p3"})
    r = ops(client, ver, {"op": "replace_graph", "graph": before["graph"], "scope": before["scope"]})
    assert r.json()["graph"] == before["graph"]
    assert summary(r.json()) == summary(before)


def test_AC_H23_undo_never_erases_a_change_made_somewhere_else(client):
    _, ver = new_model(client)
    start = client.get(f"/api/versions/{ver}").json()
    mine = ops(client, ver, {"op": "add_node", "node": activity("a1", "Enter order", 1, 10, 99)}).json()
    assert mine["edited_from"] == start["version"]["fingerprint"]
    # Read again from the database, the content is recognised as the same.
    assert client.get(f"/api/versions/{ver}").json()["version"]["fingerprint"] \
        == mine["version"]["fingerprint"]
    theirs = ops(client, ver, {"op": "add_node", "node": activity("a2", "Check order", 1, 5, 99)}).json()
    back = {"op": "replace_graph", "graph": start["graph"], "scope": start["scope"]}
    refused = ops(client, ver, {**back, "expected": mine["version"]["fingerprint"]})
    assert refused.status_code == 409 and "somewhere else" in refused.text
    assert len(client.get(f"/api/versions/{ver}").json()["graph"]["nodes"]) == 2
    done = ops(client, ver, {**back, "expected": theirs["version"]["fingerprint"]})
    assert done.status_code == 200 and done.json()["graph"]["nodes"] == []


def test_AC_H27_an_edit_made_on_an_older_map_is_refused_so_that_the_page_can_look_first(client):
    _, ver = new_model(client)
    old = client.get(f"/api/versions/{ver}").json()["version"]["fingerprint"]
    ops(client, ver, {"op": "add_node", "node": activity("a1", "Enter order", 1, 10, 99)})
    late = {"operations": [{"op": "add_node", "node": activity("a2", "Check order", 1, 10, 99)}], "expected": old}
    r = client.post(f"/api/versions/{ver}/operations", json=late)
    assert r.status_code == 409 and "somewhere else" in r.text
    assert len(client.get(f"/api/versions/{ver}").json()["graph"]["nodes"]) == 1


def test_AC_H28_an_archived_map_leaves_everything_and_comes_back_whole(client):
    import uuid
    org = f"Archive {uuid.uuid4().hex}"
    at = {"organization": org}

    def make(name):
        return client.post("/api/models", json={"name": name, "organization": org, "value_stream": {
            "name": name, "request": "r", "deliverable": "d", "customer": "c"}}).json()

    base, other = make("Base"), make("Other")
    plan = client.post(f"/api/versions/{base['version_id']}/improved").json()
    further = client.post(f"/api/versions/{plan['version_id']}/improved").json()
    client.post("/api/company/links", json={"from_model_id": base["model_id"], "to_model_id": other["model_id"],
                                            "kind": "Triggers", "description": ""})
    before = client.get("/api/company", params=at).json()
    assert len(before["streams"]) == 4 and len(before["links"]) == 1
    assert client.post(f"/api/models/{base['model_id']}/archive").json() == {"maps": 3}

    after = client.get("/api/company", params=at).json()
    assert [s["name"] for s in after["streams"]] == ["Other"] and after["links"] == []
    assert len(client.get("/api/company/export", params=at).json()["streams"]) == 1
    assert base["model_id"] not in [m["id"] for m in client.get("/api/models").json()]
    [entry] = [m for m in client.get("/api/archive").json() if m["organization"] == org]
    assert entry["name"] == "Base" and len(entry["with_it"]) == 2
    # It can be read, not changed.
    v = client.get(f"/api/versions/{plan['version_id']}").json()
    assert v["version"]["archived"]
    assert ops(client, plan["version_id"], {"op": "add_node", "node": activity("a1", "Do it", 1, 1, 99)}).status_code == 409
    for action in ("publish", "improved"):
        assert client.post(f"/api/versions/{base['version_id']}/{action}").status_code == 409
    assert client.get(f"/api/versions/{plan['version_id']}/comparison").json()["state"] == "missing"
    assert client.post(f"/api/models/{base['model_id']}/archive").status_code == 409

    assert client.post(f"/api/models/{base['model_id']}/restore").json() == {"maps": 3}
    assert client.get("/api/company", params=at).json() == before
    assert client.post(f"/api/models/{base['model_id']}/restore").status_code == 404
    # A plan can go alone; the map it improves stays.
    assert client.post(f"/api/models/{further['model_id']}/archive").json() == {"maps": 1}
    assert len(client.get("/api/company", params=at).json()["streams"]) == 3
