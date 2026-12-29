"""Application services for models and versions.

A published version is immutable: there is no operation here that edits one.
Editing a published version means creating a new draft that names it as parent.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any

from pydantic import ValidationError

from vsm.analytics.engine import ENGINE_VERSION, analyze
from vsm.analytics.results import Analysis
from vsm.analytics.targets import stream_targets
from vsm.analytics.waterfall import waterfall
from vsm.domain.carriers import CarrierBook, example_book
from vsm.domain.company import LinkKind, StreamLink
from vsm.domain.model import Improves, ModelGraph
from vsm.domain.valuestream import CharterScope, ValueStream
from vsm.integration.exchange import (
    COMPANY_FORMAT,
    FORMAT_VERSION,
    CompanyDocument,
    export_document,
)
from vsm.modeling.operations import Operation, OperationError, ReplaceGraph, apply_operations
from vsm.persistence.store import Store, VersionRecord, new_id
from vsm.projections.company import StreamEntry, company_overview
from vsm.projections.comparison import compare


class NotFound(LookupError):
    pass


class Immutable(RuntimeError):
    """An attempt to modify a published version."""


class Invalid(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def problems_of(exc: ValidationError) -> list[str]:
    out = []
    for err in exc.errors():
        where = ".".join(str(p) for p in err["loc"])
        out.append(f"{where}: {err['msg']}" if where else err["msg"])
    return out


def fingerprint(graph: ModelGraph, scope: CharterScope | None) -> str:
    """Identifies the content of a version, so that a stale edit can be recognised."""
    text = graph.model_dump_json() + (scope.model_dump_json() if scope else "")
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def entity_key(entity_ids: list[str]) -> str:
    return ",".join(sorted(entity_ids))


class ModelingService:
    def __init__(self, store: Store) -> None:
        self.store = store

    # ---- models ------------------------------------------------------------

    def create_model(self, value_stream: ValueStream, name: str, user: str,
                     graph: ModelGraph | None = None,
                     scope: CharterScope | None = None) -> tuple[str, str]:
        vs_id = self.store.create_value_stream(value_stream, user)
        return self.store.create_model(vs_id, name, graph or ModelGraph(), scope, user)

    def model_overview(self, model_id: str) -> dict[str, Any]:
        m = self.store.get_model(model_id)
        if m is None:
            raise NotFound(f"model {model_id}")
        return {**m, "value_stream": self.store.get_value_stream(m["value_stream_id"]),
                "versions": self.store.list_versions(model_id)}

    # ---- versions ------------------------------------------------------------

    def version(self, version_id: str) -> VersionRecord:
        v = self.store.get_version(version_id)
        if v is None:
            raise NotFound(f"version {version_id}")
        return v

    def analysis(self, v: VersionRecord) -> Analysis:
        return analyze(v.graph, v.scope)

    def apply(self, version_id: str, operations: list[Operation], user: str,
              expected: str | None = None) -> VersionRecord:
        v = self.version(version_id)
        if v.status != "draft":
            raise Immutable(f"version {v.number} is locked and cannot be changed")
        self._in_use(v.model_id)
        base = fingerprint(v.graph, v.scope)
        if expected is not None and expected != base:
            raise Immutable("This map was also changed somewhere else, and the same thing was changed "
                            "there. You now see the latest map: make your change again if it is still needed.")
        for op in operations:
            # Putting a whole earlier map back would erase what someone else did since.
            if isinstance(op, ReplaceGraph) and op.expected is not None and op.expected != base:
                raise Immutable("This map was also changed somewhere else, so that step cannot be "
                                "undone without losing the other change. You now see the latest map.")
        try:
            graph, scope = apply_operations(v.graph, v.scope, operations)
        except ValidationError as exc:
            raise Invalid(problems_of(exc)) from exc
        except OperationError as exc:
            raise Invalid([str(exc)]) from exc
        saved = self.store.save_draft(
            version_id, graph, scope, user, [op.model_dump(mode="json") for op in operations],
            previous=v.graph)
        if not saved:  # published by someone else in the meantime
            raise Immutable(f"version {v.number} is locked and cannot be changed")
        v.graph, v.scope, v.edited_from = graph, scope, base
        return v

    def publish(self, version_id: str, user: str) -> VersionRecord:
        v = self.version(version_id)
        if v.status != "draft":
            raise Immutable(f"version {v.number} is already locked")
        self._in_use(v.model_id)
        result = self.analysis(v)
        errors = [i.message for i in result.issues if i.severity == "error"]
        if errors:
            raise Invalid(errors)
        if not self.store.publish(version_id, user, result.model_dump(mode="json"),
                                  ENGINE_VERSION):
            raise Immutable(f"version {v.number} is already locked")
        return self.version(version_id)

    def new_draft(self, version_id: str, user: str) -> str:
        v = self.version(version_id)
        if v.status != "published":
            raise Invalid(["a new draft starts from a locked version"])
        self._in_use(v.model_id)
        return self.store.create_draft_from(v, user)

    # ---- acknowledgements (SR-27) ----------------------------------------------

    def acknowledge(self, model_id: str, rule_id: str, entity_ids: list[str], reason: str,
                    user: str) -> None:
        if self.store.get_model(model_id) is None:
            raise NotFound(f"model {model_id}")
        if not reason.strip():
            raise Invalid(["acknowledging a warning needs a reason"])
        self.store.acknowledge(model_id, rule_id, entity_key(entity_ids), reason.strip(), user)

    def issues_with_acknowledgements(self, v: VersionRecord, result: Analysis) -> list[dict]:
        acks = {(a["rule_id"], a["entity_key"]): a
                for a in self.store.acknowledgements(v.model_id)}
        out = []
        for issue in result.issues:
            ack = acks.get((issue.rule_id, entity_key(issue.entity_ids)))
            out.append({**issue.model_dump(mode="json"),
                        "acknowledgement": None if ack is None else {
                            "reason": ack["reason"], "user": ack["user_name"],
                            "at": ack["at"].isoformat()}})
        return out

    # ---- the company view -------------------------------------------------------------

    def _entries(self) -> list[StreamEntry]:
        entries = []
        for m in self.store.list_models():
            v = self.version(m["latest_version_id"])
            result = self.analysis(v)
            entries.append(StreamEntry(
                model_id=m["id"], name=m["name"],
                value_stream=ValueStream.model_validate(m["value_stream"]),
                version_id=v.id, version_number=v.number, status=v.status, graph=v.graph,
                scope=v.scope, analysis=result,
                targets=stream_targets(v.graph, v.scope, result)))
        return sorted(entries, key=lambda e: e.name.casefold())

    # ---- the archive -----------------------------------------------------------------

    def _in_use(self, model_id: str) -> None:
        if self.store.archived_lead(model_id) is not None:
            raise Immutable("This map is in the archive. Bring it back to change it.")

    def archive(self, model_id: str, user: str) -> int:
        """Put a map away, with the improved versions that are plans for it. Returns how many."""
        if self.store.get_model(model_id) is None:
            raise NotFound(f"model {model_id}")
        self._in_use(model_id)
        base = {m["id"]: m["improves"]["model_id"] for m in self.list_models() if m["improves"]}
        ids = [model_id]
        for i in ids:  # grows while plans for plans are found
            ids += [k for k, b in base.items() if b == i and k not in ids]
        self.store.archive(model_id, ids, user)
        return len(ids)

    def restore(self, model_id: str, user: str) -> int:
        lead = self.store.archived_lead(model_id)
        if lead is None:
            raise NotFound(f"model {model_id} in the archive")
        return len(self.store.restore(lead, user))

    def archived(self) -> list[dict[str, Any]]:
        """What was put away, last first: one entry for a map and its plans."""
        rows = self.store.list_models(archived=True)
        filed = {m["id"]: m for m in self.list_models(rows)}
        return [{"model_id": r["id"], "name": r["name"], "organization": filed[r["id"]]["organization"],
                 "version_id": r["latest_version_id"], "archived_at": r["archived_at"].isoformat(),
                 "with_it": [x["name"] for x in rows if x["lead_id"] == r["id"] and x["id"] != r["id"]]}
                for r in sorted(rows, key=lambda r: r["archived_at"], reverse=True) if r["lead_id"] == r["id"]]

    def list_models(self, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Every map, with the company it is filed under (its title block's organization)."""
        # Read from each latest version's stored header, so that listing stays quick however
        # many maps there are.
        out, marks = [], {}
        for row in rows if rows is not None else self.store.list_models():
            m = dict(row)
            m.pop("lead_id"), m.pop("archived_at")
            header = m.pop("latest_header") or {}
            organization = ((header.get("title_block") or {}).get("organization") or "").strip()
            mark = header.get("improves")
            marks[m["id"]] = Improves.model_validate(mark) if mark else None
            out.append({**m, "organization": organization or None, "improves": None})
        for m in out:
            mark = marks[m["id"]]
            if mark is None:
                continue
            base = self._improved_from(m["id"], m["organization"], mark, out)
            m["improves"] = {"name": base["name"] if base else mark.name,
                             "model_id": base["id"] if base else None,
                             "version_id": base["latest_version_id"] if base else None}
        return out

    # ---- current state and improved version ---------------------------------------------

    @staticmethod
    def _improved_from(model_id: str, organization: str | None, mark: Any,
                       models: list[dict[str, Any]]) -> dict[str, Any] | None:
        """The map that this one improves: by id, else by name within the same company."""
        others = [m for m in models if m["id"] != model_id]
        for m in others:
            if mark.model_id and m["id"] == mark.model_id:
                return m
        same = [m for m in others
                if (m.get("organization") or "").casefold() == (organization or "").casefold()
                and m["name"].casefold() == mark.name.casefold()]
        return same[0] if same else None

    def create_improved(self, version_id: str, user: str) -> tuple[str, str]:
        """Start the improved version of a map: a copy that remembers what it improves."""
        v = self.version(version_id)
        self._in_use(v.model_id)
        m = self.store.get_model(v.model_id)
        if m is None:
            raise NotFound(f"model {v.model_id}")
        data = v.graph.model_dump(mode="json")
        data["improves"] = {"model_id": v.model_id, "name": m["name"]}
        value_stream = self.store.get_value_stream(m["value_stream_id"])
        if value_stream is None:
            raise NotFound(f"value stream of model {v.model_id}")
        model_id, new_version = self.create_model(
            value_stream, f"{m['name']} (improved)", user, ModelGraph.model_validate(data), v.scope)
        for view in ("workspace",):
            state = self.store.get_view_state(v.model_id, view, user)
            if state:
                self.store.put_view_state(model_id, view, user, state)
        self.store.record(user, "create_improved", model_id, {"from_version": version_id})
        return model_id, new_version

    def comparison(self, version_id: str) -> dict[str, Any]:
        """A map beside the one it improves, or the reason there is nothing to compare."""
        after = self.version(version_id)
        mark = after.graph.improves
        if mark is None:
            return {"state": "none", "reason": "This map is not marked as the improved version "
                                               "of another map."}
        if self.store.archived_lead(after.model_id) is not None:
            return {"state": "missing", "reason": "This map is in the archive. Bring it back to compare it."}
        models = self.list_models()
        me = next(m for m in models if m["id"] == after.model_id)
        base = self._improved_from(after.model_id, me["organization"], mark, models)
        if base is None:
            return {"state": "missing",
                    "reason": f"The map this one improves, \u201c{mark.name}\u201d, is not "
                              "among your maps."}
        before = self.version(base["latest_version_id"])
        result = compare(base["name"], (before.graph, self.analysis(before)),
                         me["name"], (after.graph, self.analysis(after)))
        return {**result, "before_version_id": before.id, "before_model_id": base["id"]}

    def _company_entries(self, organization: str | None) -> tuple[list[StreamEntry], list[Any],
                                                               list[dict[str, Any]]]:
        """The maps filed under one company (None: every map; "": maps with no company),
        the links among them, and the list of all companies."""
        entries = self._entries()
        def filed(e: StreamEntry) -> str:
            return (e.graph.title_block.organization or "").strip()
        counts: dict[str, dict[str, Any]] = {}
        for e in entries:
            rec = counts.setdefault(filed(e).casefold(), {"name": filed(e), "maps": 0})
            rec["maps"] += 1
        companies = sorted(counts.values(), key=lambda c: (c["name"] == "", c["name"].casefold()))
        if organization is not None:
            wanted = organization.strip().casefold()
            entries = [e for e in entries if filed(e).casefold() == wanted]
        ids = {e.model_id for e in entries}
        links = [link for link in self.store.list_links()
                 if link.from_model_id in ids and link.to_model_id in ids]
        return entries, links, companies

    def company(self, organization: str | None = None) -> dict[str, Any]:
        """The value streams of one company (or all of them) at their latest version,
        with dependencies and targets."""
        entries, links, companies = self._company_entries(organization)
        return {**company_overview(entries, links, self._designs(entries)), "companies": companies}

    def _designs(self, entries: list[StreamEntry]) -> dict[str, str]:
        """Improved versions whose starting map is among the entries, by the map they improve."""
        here = {e.model_id for e in entries}
        base = {m["id"]: m["improves"]["model_id"] for m in self.list_models()
                if m["id"] in here and m["improves"] and m["improves"]["model_id"] in here}
        def ends(i: str) -> bool:  # two maps that improve each other are both kept
            seen = set()
            while i in base and i not in seen:
                seen.add(i)
                i = base[i]
            return i not in base
        return {i: b for i, b in base.items() if ends(i)}

    def targets(self, version_id: str) -> list[dict[str, Any]]:
        v = self.version(version_id)
        return [t.model_dump() for t in stream_targets(v.graph, v.scope, self.analysis(v))]

    def set_value_stream(self, model_id: str, value_stream: ValueStream, user: str) -> None:
        if not self.store.update_value_stream(model_id, value_stream, user):
            raise NotFound(f"model {model_id}")

    def add_link(self, from_model_id: str, to_model_id: str, kind: LinkKind,
                 description: str, user: str) -> StreamLink:
        try:
            link = StreamLink(id=new_id(), from_model_id=from_model_id, to_model_id=to_model_id,
                              kind=kind, description=description.strip())
        except ValidationError as exc:
            raise Invalid(problems_of(exc)) from exc
        if not self.store.add_link(link, user):
            raise Invalid(["that link already exists, or one of the value streams does not"])
        return link

    def remove_link(self, link_id: str, user: str) -> None:
        if not self.store.remove_link(link_id, user):
            raise NotFound(f"link {link_id}")

    def export_company(self, name: str | None = None,
                       organization: str | None = None) -> dict[str, Any]:
        """Every map and every link of one company (or of all) in one document: the backup
        format."""
        entries, links, _ = self._company_entries(organization)
        overview = company_overview(entries, links)
        books = [b for b in self.store.list_carriers() if not b.is_empty()
                 and (organization is None
                      or b.organization.strip().casefold() == organization.strip().casefold())]
        return {
            "format": COMPANY_FORMAT, "format_version": FORMAT_VERSION,
            "name": name or overview["organization"] or "Company",
            "streams": [{"key": e.model_id,
                         "document": export_document(e.name, e.value_stream, e.scope, e.graph)}
                        for e in entries],
            "links": [{"from_key": link["from_model_id"], "to_key": link["to_model_id"],
                       "kind": link["kind"], "description": link["description"]}
                      for link in overview["links"]],
            **({"carriers": [b.model_dump(mode="json") for b in books]} if books else {}),
        }

    # ---- carriers ----------------------------------------------------------------------

    def carriers(self, organization: str) -> dict[str, Any]:
        book, revision = self.store.get_carriers(organization)
        book = book or CarrierBook(organization=organization.strip())
        return {"revision": revision, "book": book.model_dump(mode="json")}

    def save_carriers(self, organization: str, book: CarrierBook, revision: int,
                      user: str) -> dict[str, Any]:
        book = book.model_copy(update={"organization": organization.strip()})
        if not self.store.put_carriers(book, revision, user):
            raise Immutable("The carriers were changed in another window. Reload the page to see "
                            "the latest, then make your change again.")
        return self.carriers(organization)

    def fill_example_carriers(self, organization: str, today: date, user: str) -> dict[str, Any]:
        book, revision = self.store.get_carriers(organization)
        if book is not None and not book.is_empty():
            raise Invalid(["There are carriers here already, so no examples were added."])
        return self.save_carriers(organization, example_book(organization, today), revision, user)

    def pick_carrier(self, organization: str, route_id: str, unavailable: set[str],
                     today: date) -> dict[str, Any]:
        book, _ = self.store.get_carriers(organization)
        if book is None or all(r.id != route_id for r in book.routes):
            raise NotFound(f"route {route_id}")
        return waterfall(book, route_id, today, unavailable)

    def import_carriers(self, doc: CompanyDocument, user: str) -> list[str]:
        """Restore the carriers of a backup. A list that already has carriers is kept as it is."""
        notes = []
        for book in doc.carriers:
            current, revision = self.store.get_carriers(book.organization)
            if (current is not None and not current.is_empty()) \
                    or not self.store.put_carriers(book, revision, user):
                notes.append(f"{book.organization or 'The maps without a company'} already had "
                             "carriers, so the ones in this file were not brought in.")
        return notes

    def import_company(self, doc: CompanyDocument, user: str) -> dict[str, str]:
        """Create every stream and link of a validated company document, or nothing at all."""
        ids = {s.key: new_id() for s in doc.streams}
        rows = []
        for s in doc.streams:
            d = s.document
            mark = d.graph.improves
            # An improved version belongs to the copy that came with it, not to an older one.
            if mark is not None and mark.model_id in ids:
                d.graph.improves = mark.model_copy(update={"model_id": ids[mark.model_id]})
            rows.append((ids[s.key], d.value_stream, d.name, d.graph, d.scope))
        links = [StreamLink(id=new_id(), from_model_id=ids[k.from_key], to_model_id=ids[k.to_key],
                            kind=k.kind, description=k.description.strip()) for k in doc.links]
        self.store.create_many(rows, links, user)
        return ids
