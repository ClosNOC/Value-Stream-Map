"""Typed operations on a model graph.

An ordered list of these is the only way a draft is modified. The same
structure becomes the change set. Applying operations is
a pure function: it returns a new graph and never alters its input.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from vsm.domain.model import ModelGraph
from vsm.domain.valuestream import CharterScope


class _Op(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddNode(_Op):
    op: Literal["add_node"]
    node: dict[str, Any]


class UpdateNode(_Op):
    op: Literal["update_node"]
    id: str
    changes: dict[str, Any]


class RemoveNode(_Op):
    op: Literal["remove_node"]
    id: str


class AddEdge(_Op):
    op: Literal["add_edge"]
    edge: dict[str, Any]


class UpdateEdge(_Op):
    op: Literal["update_edge"]
    id: str
    changes: dict[str, Any]


class RemoveEdge(_Op):
    op: Literal["remove_edge"]
    id: str


class SetHeader(_Op):
    """Calendar, title block, settings, functions and unit conversions."""

    op: Literal["set_header"]
    calendar: dict[str, Any] | None = None
    title_block: dict[str, Any] | None = None
    settings: dict[str, Any] | None = None
    functions: list[dict[str, Any]] | None = None
    unit_conversions: list[dict[str, Any]] | None = None


class SetScope(_Op):
    op: Literal["set_scope"]
    scope: dict[str, Any] | None


class ReplaceGraph(_Op):
    """Replace the whole content of the draft. Used by undo and redo."""

    op: Literal["replace_graph"]
    graph: dict[str, Any]
    scope: dict[str, Any] | None = None
    expected: str | None = None  # the fingerprint of the content this replaces


Operation = Annotated[
    AddNode | UpdateNode | RemoveNode | AddEdge | UpdateEdge | RemoveEdge | SetHeader | SetScope
    | ReplaceGraph,
    Field(discriminator="op"),
]


class OperationError(ValueError):
    pass


def _find(items: list[dict[str, Any]], item_id: str, what: str) -> dict[str, Any]:
    for item in items:
        if item["id"] == item_id:
            return item
    raise OperationError(f"{what} {item_id!r} does not exist")


def apply_operations(
    graph: ModelGraph, scope: CharterScope | None, operations: list[Operation]
) -> tuple[ModelGraph, CharterScope | None]:
    """Apply operations in order and validate the result once, at the end."""
    data = graph.model_dump(mode="json")
    scope_data = scope.model_dump(mode="json") if scope else None
    nodes: list[dict[str, Any]] = data["nodes"]
    edges: list[dict[str, Any]] = data["edges"]

    for op in operations:
        match op:
            case AddNode():
                if any(n["id"] == op.node.get("id") for n in nodes):
                    raise OperationError(f"node {op.node.get('id')!r} already exists")
                nodes.append(op.node)
            case UpdateNode():
                if "id" in op.changes or "type" in op.changes:
                    raise OperationError("a node's id and type cannot be changed")
                _find(nodes, op.id, "node").update(op.changes)
            case RemoveNode():
                _find(nodes, op.id, "node")
                doomed = {op.id}
                grew = True
                while grew:  # a removed activity takes its lower-level model with it
                    grew = False
                    for e in edges:
                        if e["type"] == "Contains" and e["source"] in doomed \
                                and e["target"] not in doomed:
                            doomed.add(e["target"])
                            grew = True
                gone_edges = {e["id"] for e in edges
                              if e["source"] in doomed or e["target"] in doomed}
                nodes[:] = [n for n in nodes if n["id"] not in doomed]
                edges[:] = [e for e in edges if e["id"] not in gone_edges]
                for n in nodes:
                    if n["type"] == "Annotation":
                        n["targets"] = [t for t in n.get("targets", [])
                                        if t not in doomed and t not in gone_edges]
            case AddEdge():
                if any(e["id"] == op.edge.get("id") for e in edges):
                    raise OperationError(f"edge {op.edge.get('id')!r} already exists")
                edges.append(op.edge)
            case UpdateEdge():
                if "id" in op.changes:
                    raise OperationError("an edge's id cannot be changed")
                _find(edges, op.id, "edge").update(op.changes)
            case RemoveEdge():
                _find(edges, op.id, "edge")
                edges[:] = [e for e in edges if e["id"] != op.id]
                for n in nodes:
                    if n["type"] == "Annotation":
                        n["targets"] = [t for t in n.get("targets", []) if t != op.id]
            case SetHeader():
                for key in ("calendar", "title_block", "settings", "functions",
                            "unit_conversions"):
                    value = getattr(op, key)
                    if value is not None:
                        data[key] = value
            case SetScope():
                scope_data = op.scope
            case ReplaceGraph():
                data = dict(op.graph)
                nodes, edges = data.setdefault("nodes", []), data.setdefault("edges", [])
                scope_data = op.scope

    new_graph = ModelGraph.model_validate(data)
    new_scope = CharterScope.model_validate(scope_data) if scope_data is not None else None
    return new_graph, new_scope
