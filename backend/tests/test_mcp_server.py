"""MCP server: what an AI assistant can and cannot do."""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys

import pytest
from fixtures import five_steps

from vsm.domain.valuestream import ValueStream
from vsm.mcp_server.main import build_server
from vsm.mcp_server.tools import MapTools, ToolError
from vsm.modeling.service import ModelingService

VS = ValueStream(name="Generic", request="Request", deliverable="Deliverable", customer="Customer")
READ = {"list_maps", "get_map", "get_metrics", "explain_metric", "list_issues", "list_rules",
        "export_map", "get_company_overview", "get_improvement_targets"}
WRITE = {"create_map", "add_activity", "add_flow", "apply_operations", "import_map", "new_draft"}


def figure(store) -> str:
    return ModelingService(store).create_model(VS, "Five steps", "local", five_steps())[1]


def names(server) -> set[str]:
    return {t.name for t in asyncio.run(server.list_tools())}


def test_MCP_read_only_by_default_offers_no_editing_tool(store):
    assert names(build_server(MapTools(store))) == READ
    assert names(build_server(MapTools(store, allow_edits=True))) == READ | WRITE


def test_MCP_no_tool_publishes_acknowledges_or_replaces_a_model(store):
    offered = names(build_server(MapTools(store, allow_edits=True)))
    assert not {n for n in offered if "publish" in n or "acknowledge" in n or "replace" in n}


def test_MCP_metrics_are_the_engines_with_kind_and_origin(store):
    tools = MapTools(store)
    m = {x["id"]: x for x in tools.get_metrics(figure(store))["reference_metrics"]}
    assert m["ACTIVITY_RATIO"]["display"] == "3.5%"
    assert m["ACTIVITY_RATIO"]["kind"] == "Calculated"
    assert m["ACTIVITY_RATIO"]["citation"] == "[FIG 1.2, FIG 1.4]"
    assert "figure in the reference" in m["ACTIVITY_RATIO"]["origin"]


def test_MCP_explain_metric_gives_formula_inputs_and_assumptions(store):
    e = MapTools(store).explain_metric(figure(store), "TOTAL_LT")
    assert "Sum of lead time" in e["formula"] and len(e["inputs"]) == 5 and e["assumptions"]
    with pytest.raises(ToolError, match="Known metric ids"):
        MapTools(store).explain_metric(figure(store), "NOPE")


def test_MCP_get_map_describes_activities_and_flows(store):
    m = MapTools(store).get_map(figure(store))
    assert [a["name"] for a in m["activities"]] == [f"Step {i}" for i in range(1, 6)]
    assert m["activities"][2]["lead_time"] == "6 days"
    assert m["version"]["editable"] is False
    assert sum(f["type"] == "InformationFlow" for f in m["flows"]) == 4


def test_MCP_editing_is_refused_when_switched_off(store):
    with pytest.raises(ToolError, match="switched off"):
        MapTools(store).add_activity(figure(store), "Enter order")


def test_MCP_an_assistant_builds_a_map_and_every_edit_is_audited(store):
    tools = MapTools(store, allow_edits=True, actor="ai:test")
    ver = tools.create_map("Order fulfilment", "Order", "Delivered order", "Retailers")["version_id"]
    a = tools.add_activity(ver, "Enter order", lead_time=1, process_time=10,
                           percent_complete_accurate=90, function_name="Sales")["activity_id"]
    b = tools.add_activity(ver, "Ship order", lead_time=2, process_time=30,
                           percent_complete_accurate=95, function_name="Sales",
                           value_source="TeamEstimate")["activity_id"]
    tools.add_flow(ver, "customer", a)
    tools.add_flow(ver, a, b, queue_count=12, queue_unit="order")
    result = tools.add_flow(ver, b, "customer")
    shown = {m["id"]: m["display"] for m in result["summary_metrics"]}
    assert shown["TOTAL_LT"] == "3 days" and shown["ROLLED_PCA"] == "85.5%"

    graph = store.get_version(ver).graph
    assert len(graph.functions) == 1  # "Sales" was created once and reused
    # A value entered by an assistant is an assumption unless a source is stated.
    assert graph.node(a).lead_time.provenance.source.value == "Assumption"
    assert graph.node(b).lead_time.provenance.source.value == "TeamEstimate"
    entries = [e for e in store.audit_log() if e["target"] == ver]
    assert entries and {e["user_name"] for e in entries} == {"ai:test"}


def test_MCP_a_published_version_cannot_be_changed_by_an_assistant(store):
    ver = figure(store)
    ModelingService(store).publish(ver, "local")
    tools = MapTools(store, allow_edits=True)
    with pytest.raises(ToolError, match="published and cannot be changed"):
        tools.add_activity(ver, "Enter order")
    with pytest.raises(ToolError, match="published"):
        tools.apply_operations(ver, [{"op": "remove_node", "id": "p1"}])
    draft = tools.new_draft(ver)["version_id"]
    assert tools.add_activity(draft, "Enter order")["status"] == "draft"


def test_MCP_invalid_or_wholesale_changes_are_refused(store):
    tools = MapTools(store, allow_edits=True)
    ver = figure(store)
    before = tools.export_map(ver)
    with pytest.raises(ToolError, match="Nothing was changed"):
        tools.add_flow(ver, "p1", "ghost")
    with pytest.raises(ToolError, match="replace_graph is not available"):
        tools.apply_operations(ver, [{"op": "replace_graph", "graph": {}}])
    assert tools.export_map(ver) == before


def test_MCP_a_real_client_session_over_stdio(store):
    """Starts the server as a process and talks to it the way Claude Desktop would."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    ver = figure(store)
    env = {**os.environ, "VSM_DATABASE_URL": str(store.engine.url.render_as_string(False))}
    env.pop("VSM_MCP_ALLOW_EDITS", None)
    params = StdioServerParameters(command=sys.executable, args=["-m", "vsm.mcp_server.main"],
                                   env=env, cwd=str(pathlib.Path(__file__).parents[1]))

    async def talk():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            init = await session.initialize()
            listed = {t.name for t in (await session.list_tools()).tools}
            result = await session.call_tool("get_metrics", {"version_id": ver})
            failed = await session.call_tool("get_map", {"version_id": "missing"})
            return init, listed, result, failed

    init, listed, result, failed = asyncio.run(talk())
    assert "read-only" in init.instructions and listed == READ
    payload = json.loads(result.content[0].text)
    assert [m["display"] for m in payload["reference_metrics"]] == [
        "12 days", "200 min", "3.5%", "31.6%"]
    assert failed.isError and "list_maps" in failed.content[0].text
