"""HTTP interface. Every operation of the workspace goes through it.

The API calculates nothing itself: metrics and issues come from the analytics
module, views from the projections module.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from vsm.analytics.engine import analyze
from vsm.api.guard import Access, Guard
from vsm.analytics.levers import Whole
from vsm.analytics.results import Analysis, IssueResult
from vsm.analytics.targets import stream_targets
from vsm.domain.model import Customer, ModelGraph, TitleBlock
from vsm.domain.rules import CATALOGUE
from vsm.domain.valuestream import CharterScope, ValueStream
from vsm.domain.carriers import CarrierBook
from vsm.domain.company import LinkKind
from vsm.integration import assistants
from vsm.integration.exchange import export_document, parse_company, parse_document
from vsm.modeling.operations import Operation
from vsm.projections.start import same_answer, starting_points
from vsm.modeling.service import fingerprint, Immutable, Invalid, ModelingService, NotFound
from vsm.persistence.store import Store, VersionRecord
from vsm.projections.insights import insights
from vsm.projections.presentation import overview, presentation
from vsm.projections.views import conventional_map, topology

LOCAL_USER = "local"  # one person uses one copy


class NewModel(BaseModel):
    name: str = Field(min_length=1)
    value_stream: ValueStream
    organization: str | None = None  # the company the map is filed under
    place_customer: bool = False  # start with the customer already on the map


class Operations(BaseModel):
    operations: list[Operation] = Field(min_length=1)
    expected: str | None = None  # the fingerprint of the map these edits were made on


class NewLink(BaseModel):
    from_model_id: str
    to_model_id: str
    kind: LinkKind
    description: str = ""


class SaveCarriers(BaseModel):
    revision: int = Field(ge=0)  # the one this edit started from
    book: CarrierBook


class Connect(BaseModel):
    allow_edits: bool = False


class Code(BaseModel):
    code: str = Field(max_length=200)


class NewFeedback(BaseModel):
    kind: Literal["confusing", "broken", "idea", "good"]
    page: str = Field(max_length=200)
    text: str = Field(min_length=1, max_length=4000)


class Acknowledge(BaseModel):
    rule_id: str
    entity_ids: list[str] = []
    reason: str


class VersionInfo(BaseModel):
    id: str
    model_id: str
    number: int
    status: str
    parent_id: str | None
    created_by: str
    created_at: str
    published_at: str | None
    archived: bool = False
    fingerprint: str  # changes whenever the content does


class AcknowledgementInfo(BaseModel):
    reason: str
    user: str
    at: str


class IssueView(IssueResult):
    acknowledgement: AcknowledgementInfo | None = None


class AnalysisView(Analysis):
    issues: list[IssueView]  # type: ignore[assignment]


class VersionBundle(BaseModel):
    """A version with everything the workspace shows for it."""

    version: VersionInfo
    edited_from: str | None = None  # after an edit: the content the edit was applied to
    graph: ModelGraph
    scope: CharterScope | None
    analysis: AnalysisView
    targets: list[dict[str, Any]]
    views: dict[str, Any]


def create_app(store: Store, *, web_dir: Path | None = None,
               access: Access | None = None) -> FastAPI:
    app = FastAPI(title="Value Stream Management Platform", version="0.1.0",
                  docs_url=None, redoc_url=None, openapi_url=None)  # those pages load code from the internet
    app.add_middleware(Guard, access=access)
    service = ModelingService(store)
    app.state.store = store

    def fail(exc: Exception) -> HTTPException:
        if isinstance(exc, NotFound):
            return HTTPException(404, {"problems": [f"not found: {exc}"]})
        if isinstance(exc, Immutable):
            return HTTPException(409, {"problems": [str(exc)]})
        if isinstance(exc, Invalid):
            return HTTPException(422, {"problems": exc.problems})
        raise exc

    def bundle(v: VersionRecord) -> dict[str, Any]:
        """A version with everything the workspace shows for it."""
        result = service.analysis(v)
        analysis = result.model_dump(mode="json")
        analysis["issues"] = service.issues_with_acknowledgements(v, result)
        whole = Whole(v.graph, result, v.scope)
        talk = presentation(v.graph, result, v.scope, whole)
        found = insights(v.graph, result, v.scope, whole)
        targets = stream_targets(v.graph, v.scope, result)
        drawn = conventional_map(v.graph, result, v.scope)
        same_answer(drawn["time_story"], found)
        return {
            "version": {"id": v.id, "model_id": v.model_id, "number": v.number,
                        "status": v.status, "parent_id": v.parent_id,
                        "created_by": v.created_by, "created_at": v.created_at.isoformat(),
                        "published_at": v.published_at.isoformat() if v.published_at else None,
                        "archived": store.archived_lead(v.model_id) is not None,
                        "fingerprint": fingerprint(v.graph, v.scope)},
            "edited_from": v.edited_from,
            "graph": v.graph.model_dump(mode="json"),
            "scope": v.scope.model_dump(mode="json") if v.scope else None,
            "analysis": analysis,
            "targets": [t.model_dump() for t in targets],
            "views": {"conventional_map": drawn,
                      "topology": topology(v.graph, result),
                      "insights": found,
                      "start": starting_points(targets, found, v.graph),
                      "presentation": talk,
                      "overview": overview(v.graph, result, v.scope, talk)},
        }

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/session", status_code=204)
    def session() -> None:
        """Answers only to someone with the key: the guard refuses everyone else."""

    @app.post("/api/session")
    def open_session(body: Code) -> dict[str, str]:
        key = access.redeem(body.code) if access else ""
        if key is None:
            raise HTTPException(401, {"problems": ["That link was used before. Open the program from its start file again."]})
        return {"key": key}

    @app.get("/api/rules")
    def rules() -> list[dict[str, Any]]:
        return [{"id": r.id, "title": r.title, "severity": r.severity.value, "tag": r.tag.value,
                 "citation": r.citation, "spec": r.spec} for r in CATALOGUE]

    @app.get("/api/models")
    def list_models() -> list[dict[str, Any]]:
        return service.list_models()

    @app.post("/api/models", status_code=201)
    def create_model(body: NewModel, x_user: str = Header(LOCAL_USER)) -> dict[str, str]:
        graph = ModelGraph()
        if body.organization and body.organization.strip():
            graph.title_block = TitleBlock(organization=body.organization.strip(),
                                           value_stream_name=body.name)
        if body.place_customer:
            graph = ModelGraph(title_block=graph.title_block, nodes=[
                Customer(id="customer", name=body.value_stream.customer)])
        model_id, version_id = service.create_model(body.value_stream, body.name, x_user, graph)
        return {"model_id": model_id, "version_id": version_id}

    @app.get("/api/models/{model_id}")
    def get_model(model_id: str) -> dict[str, Any]:
        try:
            return service.model_overview(model_id)
        except NotFound as exc:
            raise fail(exc) from exc

    @app.get("/api/versions/{version_id}", response_model=VersionBundle)
    def get_version(version_id: str) -> dict[str, Any]:
        try:
            return bundle(service.version(version_id))
        except NotFound as exc:
            raise fail(exc) from exc

    @app.get("/api/archive")
    def archive_list() -> list[dict[str, Any]]:
        return service.archived()

    @app.post("/api/models/{model_id}/archive")
    def archive(model_id: str, x_user: str = Header(LOCAL_USER)) -> dict[str, int]:
        try:
            return {"maps": service.archive(model_id, x_user)}
        except (NotFound, Immutable) as exc:
            raise fail(exc) from exc

    @app.post("/api/models/{model_id}/restore")
    def restore(model_id: str, x_user: str = Header(LOCAL_USER)) -> dict[str, int]:
        try:
            return {"maps": service.restore(model_id, x_user)}
        except NotFound as exc:
            raise fail(exc) from exc

    @app.post("/api/versions/{version_id}/improved", status_code=201)
    def create_improved(version_id: str, x_user: str = Header(LOCAL_USER)) -> dict[str, str]:
        """Start the improved (future-state) version of this map."""
        try:
            model_id, new_version = service.create_improved(version_id, x_user)
        except (NotFound, Immutable) as exc:
            raise fail(exc) from exc
        return {"model_id": model_id, "version_id": new_version}

    @app.get("/api/versions/{version_id}/comparison")
    def comparison(version_id: str) -> dict[str, Any]:
        """This map beside the map it improves."""
        try:
            return service.comparison(version_id)
        except NotFound as exc:
            raise fail(exc) from exc

    @app.post("/api/versions/{version_id}/operations", response_model=VersionBundle)
    def apply(version_id: str, body: Operations,
              x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        try:
            return bundle(service.apply(version_id, body.operations, x_user, body.expected))
        except (NotFound, Immutable, Invalid) as exc:
            raise fail(exc) from exc

    @app.post("/api/versions/{version_id}/publish", response_model=VersionBundle)
    def publish(version_id: str, x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        try:
            return bundle(service.publish(version_id, x_user))
        except (NotFound, Immutable, Invalid) as exc:
            raise fail(exc) from exc

    @app.post("/api/versions/{version_id}/draft", status_code=201)
    def new_draft(version_id: str, x_user: str = Header(LOCAL_USER)) -> dict[str, str]:
        try:
            return {"version_id": service.new_draft(version_id, x_user)}
        except (NotFound, Immutable, Invalid) as exc:
            raise fail(exc) from exc

    @app.get("/api/versions/{version_id}/stored-analysis")
    def stored_analysis(version_id: str) -> dict[str, Any]:
        row = store.stored_analysis(version_id)
        if row is None:
            raise HTTPException(404, {"problems": ["no stored analysis for this version"]})
        return {**row, "created_at": row["created_at"].isoformat()}

    @app.get("/api/versions/{version_id}/export")
    def export(version_id: str) -> dict[str, Any]:
        try:
            v = service.version(version_id)
            overview = service.model_overview(v.model_id)
        except NotFound as exc:
            raise fail(exc) from exc
        return export_document(overview["name"], overview["value_stream"], v.scope, v.graph)

    @app.post("/api/import", status_code=201)
    def import_model(document: dict[str, Any],
                     x_user: str = Header(LOCAL_USER)) -> dict[str, str]:
        doc, problems = parse_document(document)
        if doc is None:
            raise HTTPException(422, {"problems": problems})
        try_out([doc])
        model_id, version_id = service.create_model(
            doc.value_stream, doc.name, x_user, doc.graph, doc.scope)
        return {"model_id": model_id, "version_id": version_id}

    def try_out(docs: list[Any]) -> None:
        """Works a file out once before anything of it is stored, so that a file that cannot
        be shown never ends up among the maps."""
        try:
            for d in docs:
                analyze(d.graph, d.scope)
                json.dumps(d.model_dump(mode="json"), allow_nan=False)
        except Exception as exc:
            raise HTTPException(422, {"problems": [f"{d.name}: this map cannot be worked out."]}) from exc

    # ---- connecting AI assistants -----------------------------------------

    def database_url() -> str:
        return store.engine.url.render_as_string(hide_password=False)

    def assistant_entry(client_id: str, allow_edits: bool) -> dict[str, Any]:
        return assistants.server_entry(database_url(), allow_edits=allow_edits,
                                       actor=f"ai:{client_id}")

    @app.get("/api/assistants")
    def list_assistants() -> dict[str, Any]:
        available = assistants.mcp_available()
        return {
            "available": available,
            "reason": None if available else
            "The assistant connection is not installed. Run: python -m uv sync --extra mcp",
            "server_name": assistants.SERVER_NAME,
            "manual": {"mcpServers": {assistants.SERVER_NAME:
                                      assistant_entry("assistant", allow_edits=False)}},
            "clients": [vars(c.status()) for c in assistants.clients().values()],
        }

    def assistant(client_id: str) -> Any:
        found = assistants.clients().get(client_id)
        if found is None:
            raise HTTPException(404, {"problems": ["not found: assistant"]})
        if not assistants.mcp_available():
            raise HTTPException(422, {"problems": [
                "The assistant connection is not installed. Run: python -m uv sync --extra mcp"]})
        return found

    @app.post("/api/assistants/{client_id}/connect")
    def connect_assistant(client_id: str, body: Connect,
                          x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        client = assistant(client_id)
        try:
            client.connect(assistant_entry(client_id, body.allow_edits))
        except assistants.AssistantError as exc:
            raise HTTPException(422, {"problems": [str(exc)]}) from exc
        store.record(x_user, "connect_assistant", client_id, {"allow_edits": body.allow_edits})
        return vars(client.status())

    @app.post("/api/assistants/{client_id}/disconnect")
    def disconnect_assistant(client_id: str, x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        client = assistant(client_id)
        try:
            client.disconnect()
        except assistants.AssistantError as exc:
            raise HTTPException(422, {"problems": [str(exc)]}) from exc
        store.record(x_user, "disconnect_assistant", client_id, {})
        return vars(client.status())

    # ---- the company view ---------------------------------------------------------

    @app.get("/api/company")
    def company(organization: str | None = None) -> dict[str, Any]:
        return service.company(organization)

    @app.get("/api/versions/{version_id}/targets")
    def targets(version_id: str) -> list[dict[str, Any]]:
        try:
            return service.targets(version_id)
        except NotFound as exc:
            raise fail(exc) from exc

    @app.put("/api/models/{model_id}/value-stream", status_code=204)
    def set_value_stream(model_id: str, body: ValueStream,
                         x_user: str = Header(LOCAL_USER)) -> None:
        try:
            service.set_value_stream(model_id, body, x_user)
        except NotFound as exc:
            raise fail(exc) from exc

    @app.post("/api/company/links", status_code=201)
    def add_link(body: NewLink, x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        try:
            return service.add_link(body.from_model_id, body.to_model_id, body.kind,
                                    body.description, x_user).model_dump(mode="json")
        except Invalid as exc:
            raise fail(exc) from exc

    @app.delete("/api/company/links/{link_id}", status_code=204)
    def remove_link(link_id: str, x_user: str = Header(LOCAL_USER)) -> None:
        try:
            service.remove_link(link_id, x_user)
        except NotFound as exc:
            raise fail(exc) from exc

    @app.get("/api/company/export")
    def export_company(organization: str | None = None) -> dict[str, Any]:
        return service.export_company(organization=organization)

    @app.post("/api/company/import", status_code=201)
    def import_company(document: dict[str, Any],
                       x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        doc, problems = parse_company(document)
        if doc is None:
            raise HTTPException(422, {"problems": problems})
        try_out([x.document for x in doc.streams])
        ids = service.import_company(doc, x_user)
        return {"model_ids": ids, "notes": service.import_carriers(doc, x_user)}

    # ---- carriers: who to call first for a load ------------------------------------

    @app.get("/api/carriers")
    def carriers(organization: str = "") -> dict[str, Any]:
        return service.carriers(organization)

    @app.put("/api/carriers")
    def save_carriers(body: SaveCarriers, organization: str = "",
                      x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        try:
            return service.save_carriers(organization, body.book, body.revision, x_user)
        except Immutable as exc:
            raise fail(exc) from exc

    @app.post("/api/carriers/example", status_code=201)
    def example_carriers(organization: str = "",
                         x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        try:
            return service.fill_example_carriers(organization, date.today(), x_user)
        except (Invalid, Immutable) as exc:
            raise fail(exc) from exc

    @app.get("/api/carriers/pick")
    def pick_carrier(route: str, organization: str = "",
                     unavailable: list[str] = Query([])) -> dict[str, Any]:
        try:
            return service.pick_carrier(organization, route, set(unavailable), date.today())
        except NotFound as exc:
            raise fail(exc) from exc

    @app.get("/api/models/{model_id}/view-state/{view}")
    def get_view_state(model_id: str, view: str,
                       x_user: str = Header(LOCAL_USER)) -> dict[str, Any]:
        return store.get_view_state(model_id, view, x_user)

    @app.put("/api/models/{model_id}/view-state/{view}", status_code=204)
    def put_view_state(model_id: str, view: str, state: dict[str, Any],
                       x_user: str = Header(LOCAL_USER)) -> None:
        if store.get_model(model_id) is None:
            raise HTTPException(404, {"problems": ["not found: model"]})
        store.put_view_state(model_id, view, x_user, state)

    @app.post("/api/models/{model_id}/acknowledgements", status_code=204)
    def acknowledge(model_id: str, body: Acknowledge,
                    x_user: str = Header(LOCAL_USER)) -> None:
        try:
            service.acknowledge(model_id, body.rule_id, body.entity_ids, body.reason, x_user)
        except (NotFound, Invalid) as exc:
            raise fail(exc) from exc

    @app.get("/api/audit")
    def audit(limit: int = 200) -> list[dict[str, Any]]:
        return [{**row, "at": row["at"].isoformat()} for row in store.audit_log(limit)]

    # ---- feedback: kept here, never sent ----------------------------------------------

    @app.get("/api/feedback")
    def feedback() -> list[dict[str, Any]]:
        return [{**f, "at": f["at"].isoformat()} for f in store.list_feedback()]

    @app.post("/api/feedback", status_code=204)
    def add_feedback(body: NewFeedback) -> None:
        if not body.text.strip():
            raise HTTPException(422, {"problems": ["Write a few words first."]})
        store.add_feedback(body.kind, body.page, body.text.strip())

    @app.delete("/api/feedback/{feedback_id}", status_code=204)
    def remove_feedback(feedback_id: str) -> None:
        if not store.remove_feedback(feedback_id):
            raise HTTPException(404, {"problems": ["not found: feedback"]})

    if web_dir is not None:  # last, so that it never hides an API address
        app.mount("/", StaticFiles(directory=web_dir, html=True))

    return app
