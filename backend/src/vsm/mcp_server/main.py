"""MCP server: lets an AI assistant such as Claude or ChatGPT read and, if
enabled, edit value stream maps.

    uv run --extra mcp vsm-mcp                 stdio, for Claude Desktop and Claude Code

Environment:
    VSM_DATABASE_URL        where the maps are kept (default: this user's own file)
    VSM_MCP_ALLOW_EDITS=1   also offer the editing tools (drafts only). Off by default.
    VSM_MCP_ACTOR           name recorded in the audit log (default "ai:assistant")

Whatever an assistant reads through this server is sent to that assistant's
provider. Connecting one is the act of enabling that.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from vsm.mcp_server.tools import MapTools, ToolError
from vsm.persistence.store import DatabaseUnavailable, Store, default_url

INSTRUCTIONS = """\
This server gives access to a value stream management platform based on Martin and
Osterling's "Value Stream Mapping" (2013).

A map is a graph: a customer, activities (process blocks), information systems and external
parties, connected by work, material and information flows. An activity carries lead time
(LT), process time (PT) and percent complete and accurate (%C&A). An activity can contain
lower-level steps.

How to work with it:
- Start with get_company_overview to see every value stream and what they depend on, and
  get_improvement_targets to see where the evidence points. Then get_map for detail.
- where_to_start gives two answers that are not blended: what limits the volume, and what
  would make it faster. Say both, and say how much of the time is estimated.
- Numbers come from the platform's deterministic engine. Quote what get_metrics returns,
  with its unit. Do not recompute, round differently or estimate missing values. When a
  metric is "incomplete" or "notComputable", say so and give the reason it states.
- Each metric and rule states its origin: the reference book (with a citation), or this
  project's own extension. Keep that distinction when you report. "Graph-derived" values use
  the project's own rules for parallel and branching maps.
- The activity ratio is total process time over total lead time. It is not a value-added
  ratio; never call it one.
- You advise; people decide. You cannot publish a version or acknowledge a warning. A
  published version cannot be changed.
"""

EDIT_INSTRUCTIONS = """\
- Editing is enabled for drafts. Every change you make is recorded in the audit log under
  your name. Values you enter are recorded as assumptions unless you state their source
  with value_source (DirectObservation, SystemData, TeamEstimate). Do not mark a value as
  observed unless the person told you it was.
- Name activities verb plus noun ("Enter order", not "Order entry").
- After editing, check list_issues and tell the person what the platform flagged.
"""

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
WRITES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)


def build_server(tools: MapTools, *, host: str = "127.0.0.1", port: int = 8765) -> FastMCP:
    server = FastMCP(
        "value-stream-maps",
        instructions=INSTRUCTIONS + (EDIT_INSTRUCTIONS if tools.allow_edits else
                                     "- This connection is read-only.\n"),
        host=host, port=port)

    def guarded(fn):
        """Report a ToolError to the assistant as a plain message."""
        import functools

        @functools.wraps(fn)
        def run(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except ToolError as exc:
                raise ValueError(str(exc)) from None
        return run

    @server.tool(annotations=READ_ONLY)
    @guarded
    def list_maps() -> list[dict[str, Any]]:
        """List every value stream map with its latest version id and status."""
        return tools.list_maps()

    @server.tool(annotations=READ_ONLY)
    @guarded
    def get_map(version_id: str) -> dict[str, Any]:
        """Read one version of a map: value stream, charter scope, activities with their
        LT, PT and %C&A, other nodes, flows, and the summary metrics."""
        return tools.get_map(version_id)

    @server.tool(annotations=READ_ONLY)
    @guarded
    def get_metrics(version_id: str) -> dict[str, Any]:
        """All metrics the engine calculates for a version: the reference book's summary
        metrics, this project's extension metrics, and per-activity metrics."""
        return tools.get_metrics(version_id)

    @server.tool(annotations=READ_ONLY)
    @guarded
    def explain_metric(version_id: str, metric_id: str,
                       activity_id: str | None = None) -> dict[str, Any]:
        """How one metric was calculated: formula, inputs with their sources, assumptions,
        and where it is specified. Give activity_id for a per-activity metric."""
        return tools.explain_metric(version_id, metric_id, activity_id)

    @server.tool(annotations=READ_ONLY)
    @guarded
    def list_issues(version_id: str) -> list[dict[str, Any]]:
        """The rules that fire on a version, with severity, message, citation and the ids
        of the elements concerned."""
        return tools.list_issues(version_id)

    @server.tool(annotations=READ_ONLY)
    @guarded
    def get_company_overview(organization: str | None = None) -> dict[str, Any]:
        """One company at a glance: where to start, every value stream with its headline metrics, the
        links between streams, and every shared dependency (function, site, system,
        supplier, regulator, customer) with the activities that rely on it. Start here to
        understand how the company's supply chain fits together. With several companies and none named, it
        returns their names."""
        return tools.get_company_overview(organization)

    @server.tool(annotations=READ_ONLY)
    @guarded
    def get_improvement_targets(version_id: str | None = None,
                                organization: str | None = None) -> dict[str, Any]:
        """Where to look first to improve: capacity constraints, high-risk activities, the
        activities holding most of the lead time, weak hand-offs, long waits and missing
        data, each with its evidence. where_to_start is the same answer the screens give.
        Give version_id for one map (this adds what would help most), or organization
        for a whole company."""
        return tools.get_improvement_targets(version_id, organization)

    @server.tool(annotations=READ_ONLY)
    @guarded
    def list_rules() -> list[dict[str, Any]]:
        """The platform's rule catalogue, with where each rule comes from."""
        return tools.list_rules()

    @server.tool(annotations=READ_ONLY)
    @guarded
    def export_map(version_id: str) -> dict[str, Any]:
        """The complete model of a version in the platform's JSON file format."""
        return tools.export_map(version_id)

    if not tools.allow_edits:
        return server

    @server.tool(annotations=WRITES)
    @guarded
    def create_map(name: str, request: str, deliverable: str, customer: str) -> dict[str, Any]:
        """Create a new map as a draft. A value stream needs what the customer requests,
        what is delivered, and who the customer is. Adds the customer node."""
        return tools.create_map(name, request, deliverable, customer)

    @server.tool(annotations=WRITES)
    @guarded
    def add_activity(
        version_id: str, name: str, lead_time: float | None = None,
        lead_time_unit: Literal["min", "h", "day"] = "day",
        process_time: float | None = None,
        process_time_unit: Literal["min", "h", "day"] = "min",
        percent_complete_accurate: float | None = None, function_name: str | None = None,
        parent_activity_id: str | None = None,
        value_source: Literal["DirectObservation", "SystemData", "TeamEstimate",
                              "Assumption"] = "Assumption",
        value_note: str | None = None, unit_of_work: str | None = None,
        location: str | None = None, people: int | None = None,
    ) -> dict[str, Any]:
        """Add an activity to a draft. Leave a metric out when it is not known; do not
        invent one. Give parent_activity_id to add a step inside another activity.
        function_name is the department or team that performs it; it is created if new."""
        return tools.add_activity(
            version_id, name, lead_time=lead_time, lead_time_unit=lead_time_unit,
            process_time=process_time, process_time_unit=process_time_unit,
            percent_complete_accurate=percent_complete_accurate, function_name=function_name,
            parent_activity_id=parent_activity_id, value_source=value_source,
            value_note=value_note, unit_of_work=unit_of_work, location=location, people=people)

    @server.tool(annotations=WRITES)
    @guarded
    def add_flow(
        version_id: str, from_id: str, to_id: str,
        flow_type: Literal["WorkFlow", "MaterialFlow", "InformationFlow"] = "WorkFlow",
        share: float | None = None, queue_count: float | None = None,
        queue_unit: str | None = None, medium: Literal["Manual", "Electronic"] | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        """Connect two nodes of a draft. WorkFlow carries the item the customer asked for.
        share (0 to 1) is the fraction of items taking this path at a branching activity.
        queue_count is the number of items waiting at this hand-off."""
        return tools.add_flow(version_id, from_id, to_id, flow_type=flow_type, share=share,
                              queue_count=queue_count, queue_unit=queue_unit, medium=medium,
                              note=note)

    @server.tool(annotations=WRITES)
    @guarded
    def apply_operations(version_id: str, operations: list[dict[str, Any]]) -> dict[str, Any]:
        """Apply a list of low-level operations to a draft, all or nothing. Each is an object
        with "op": add_node {node}, update_node {id, changes}, remove_node {id},
        add_edge {edge}, update_edge {id, changes}, remove_edge {id},
        set_header {calendar, title_block, settings, functions, unit_conversions},
        set_scope {scope}. Use export_map to see the shape of nodes and edges."""
        return tools.apply_operations(version_id, operations)

    @server.tool(annotations=WRITES)
    @guarded
    def import_map(document: dict[str, Any]) -> dict[str, Any]:
        """Create a new map from a document in the platform's JSON file format."""
        return tools.import_map(document)

    @server.tool(annotations=WRITES)
    @guarded
    def new_draft(version_id: str) -> dict[str, Any]:
        """Start an editable draft from a published version."""
        return tools.new_draft(version_id)

    return server


def open_store() -> Store:
    store = Store(default_url())
    try:
        store.create_schema()
    except DatabaseUnavailable as exc:
        print(f"The file with the maps could not be opened: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    return store


def main() -> None:
    """Serves one assistant over standard input and output. It never listens on the network."""
    tools = MapTools(open_store(), allow_edits=os.environ.get("VSM_MCP_ALLOW_EDITS") == "1",
                     actor=os.environ.get("VSM_MCP_ACTOR", "ai:assistant"))
    build_server(tools).run(transport="stdio")


if __name__ == "__main__":
    main()
