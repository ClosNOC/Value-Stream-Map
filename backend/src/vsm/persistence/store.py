"""Storage. Only this module knows the database.

The graph of a model version is stored relationally: one row per node and per
edge, with type-specific attributes in a JSON column that the domain module
validates on the way in and out. A version is stored complete, not as a
difference from its parent.
"""

from __future__ import annotations

import os
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert

from vsm.domain.carriers import CarrierBook
from vsm.domain.company import StreamLink
from vsm.domain.model import ModelGraph
from vsm.domain.valuestream import CharterScope, ValueStream


class Moment(sa.TypeDecorator[datetime]):
    """A moment, kept in UTC. SQLite itself forgets the time zone."""

    impl = sa.DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.replace(tzinfo=UTC) if value else None


metadata = sa.MetaData()

value_stream = sa.Table(
    "value_stream", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("data", sa.JSON, nullable=False),
    sa.Column("created_at", Moment, nullable=False),
)

model = sa.Table(
    "model", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("value_stream_id", sa.ForeignKey("value_stream.id"), nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("created_at", Moment, nullable=False),
)

# A map put away. Nothing of it is deleted; it is only left out of every list.
archived_model = sa.Table(
    "archived_model", metadata,
    sa.Column("model_id", sa.ForeignKey("model.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("lead_id", sa.String(32), nullable=False),  # the map it was put away with
    sa.Column("at", Moment, nullable=False),
    sa.Column("user_name", sa.Text, nullable=False),
)

model_version = sa.Table(
    "model_version", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("model_id", sa.ForeignKey("model.id"), nullable=False),
    sa.Column("number", sa.Integer, nullable=False),
    sa.Column("status", sa.String(16), nullable=False),  # draft | published
    sa.Column("parent_id", sa.ForeignKey("model_version.id"), nullable=True),
    sa.Column("header", sa.JSON, nullable=False),  # calendar, title block, settings, functions...
    sa.Column("scope", sa.JSON, nullable=True),  # charter scope section
    sa.Column("created_by", sa.Text, nullable=False),
    sa.Column("created_at", Moment, nullable=False),
    sa.Column("published_at", Moment, nullable=True),
    sa.UniqueConstraint("model_id", "number"),
)

node = sa.Table(
    "node", metadata,
    sa.Column("version_id", sa.ForeignKey("model_version.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("node_id", sa.Text, primary_key=True),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("type", sa.String(32), nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("level", sa.Integer, nullable=True),
    sa.Column("attributes", sa.JSON, nullable=False),
)

edge = sa.Table(
    "edge", metadata,
    sa.Column("version_id", sa.ForeignKey("model_version.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("edge_id", sa.Text, primary_key=True),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("type", sa.String(32), nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("attributes", sa.JSON, nullable=False),
)

view_state = sa.Table(
    "view_state", metadata,
    sa.Column("model_id", sa.ForeignKey("model.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("view", sa.String(32), primary_key=True),
    sa.Column("user_name", sa.Text, primary_key=True),
    sa.Column("state", sa.JSON, nullable=False),
)

analysis_result = sa.Table(
    "analysis_result", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("version_id", sa.ForeignKey("model_version.id"), nullable=False),
    sa.Column("engine_version", sa.String(32), nullable=False),
    sa.Column("calendar", sa.JSON, nullable=False),
    sa.Column("result", sa.JSON, nullable=False),
    sa.Column("created_at", Moment, nullable=False),
)

acknowledgement = sa.Table(
    "acknowledgement", metadata,
    sa.Column("model_id", sa.ForeignKey("model.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("rule_id", sa.String(16), primary_key=True),
    sa.Column("entity_key", sa.Text, primary_key=True),
    sa.Column("reason", sa.Text, nullable=False),
    sa.Column("user_name", sa.Text, nullable=False),
    sa.Column("at", Moment, nullable=False),
)

stream_link = sa.Table(
    "stream_link", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("from_model_id", sa.ForeignKey("model.id", ondelete="CASCADE"), nullable=False),
    sa.Column("to_model_id", sa.ForeignKey("model.id", ondelete="CASCADE"), nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("description", sa.Text, nullable=False),
    sa.UniqueConstraint("from_model_id", "to_model_id", "kind"),
)

carrier_book = sa.Table(
    "carrier_book", metadata,
    sa.Column("organization_key", sa.Text, primary_key=True),  # name without case or extra spaces
    sa.Column("revision", sa.Integer, nullable=False),
    sa.Column("data", sa.JSON, nullable=False),
)

audit_entry = sa.Table(
    "audit_entry", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("at", Moment, nullable=False),
    sa.Column("user_name", sa.Text, nullable=False),
    sa.Column("operation", sa.Text, nullable=False),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("detail", sa.JSON, nullable=False),
)

# What someone wrote with the Feedback button. It stays here until they save it to a file.
feedback = sa.Table(
    "feedback", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("at", Moment, nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("page", sa.Text, nullable=False),
    sa.Column("text", sa.Text, nullable=False),
)

_HEADER_FIELDS = ("calendar", "title_block", "settings", "functions", "unit_conversions",
                  "improves")


def _now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex


@dataclass
class VersionRecord:
    id: str
    model_id: str
    number: int
    status: str
    parent_id: str | None
    graph: ModelGraph
    scope: CharterScope | None
    created_by: str
    created_at: datetime
    published_at: datetime | None
    edited_from: str | None = None  # set on the answer to an edit, never stored


class DatabaseUnavailable(Exception):
    """The file with the maps cannot be opened."""


def data_dir() -> Path:
    """The folder of this user that holds the maps. Never inside the program's own folder,
    so a new version of the program does not touch them."""
    if chosen := os.environ.get("VSM_DATA_DIR"):
        return Path(chosen)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "ValueStreamMaps"


def default_url() -> str:
    return os.environ.get("VSM_DATABASE_URL") or f"sqlite:///{(data_dir() / 'maps.db').as_posix()}"


class Store:
    """All database access. Each public method is one transaction."""

    def __init__(self, url: str) -> None:
        self.engine = sa.create_engine(url)
        if self.engine.dialect.name != "sqlite":
            raise ValueError("The maps are kept in a SQLite file: use a sqlite:/// address.")
        sa.event.listen(self.engine, "connect", self._on_connect)
        sa.event.listen(self.engine, "begin", lambda conn: conn.exec_driver_sql("BEGIN IMMEDIATE"))

    @staticmethod
    def _on_connect(connection: Any, _record: Any) -> None:
        connection.isolation_level = None  # transactions are opened by the "begin" event
        for setting in ("busy_timeout = 30000", "foreign_keys = ON", "journal_mode = WAL",
                        "trusted_schema = OFF"):
            connection.execute(f"PRAGMA {setting}")

    def create_schema(self) -> None:
        try:
            if path := self.engine.url.database:
                folder = Path(path).parent
                folder.mkdir(parents=True, exist_ok=True, mode=0o700)
                if not Path(path).exists():
                    Path(path).touch(mode=0o600)  # for this user only (Windows: the folder's own rights)
            metadata.create_all(self.engine)
        except (OSError, sa.exc.DatabaseError) as exc:
            raise DatabaseUnavailable(str(getattr(exc, "orig", exc))) from exc

    def drop_schema(self) -> None:
        metadata.drop_all(self.engine)

    # ---- audit -----------------------------------------------------------

    @staticmethod
    def _audit(conn: sa.Connection, user: str, operation: str, target: str,
               detail: dict[str, Any] | None = None) -> None:
        conn.execute(audit_entry.insert().values(
            at=_now(), user_name=user, operation=operation, target=target, detail=detail or {}))

    def record(self, user: str, operation: str, target: str,
               detail: dict[str, Any] | None = None) -> None:
        """Audit an action that changes nothing in the database itself."""
        with self.engine.begin() as conn:
            self._audit(conn, user, operation, target, detail)

    def audit_log(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                audit_entry.select().order_by(audit_entry.c.id.desc()).limit(limit)).mappings()
            return [dict(r) for r in rows]

    # ---- feedback about the program ----------------------------------------

    def add_feedback(self, kind: str, page: str, text: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(feedback.insert().values(id=new_id(), at=_now(), kind=kind, page=page, text=text))

    def list_feedback(self) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(feedback.select().order_by(feedback.c.at)).mappings()]

    def remove_feedback(self, feedback_id: str) -> bool:
        with self.engine.begin() as conn:
            return conn.execute(feedback.delete().where(feedback.c.id == feedback_id)).rowcount == 1

    # ---- value streams and models -------------------------------------------

    def create_value_stream(self, vs: ValueStream, user: str) -> str:
        vid = new_id()
        with self.engine.begin() as conn:
            conn.execute(value_stream.insert().values(
                id=vid, data=vs.model_dump(mode="json"), created_at=_now()))
            self._audit(conn, user, "create_value_stream", vid, {"name": vs.name})
        return vid

    def get_value_stream(self, vid: str) -> ValueStream | None:
        with self.engine.connect() as conn:
            row = conn.execute(value_stream.select().where(value_stream.c.id == vid)).first()
        return ValueStream.model_validate(row.data) if row else None

    def archive(self, lead_id: str, model_ids: list[str], user: str) -> None:
        with self.engine.begin() as conn:
            for mid in model_ids:
                conn.execute(insert(archived_model).values(
                    model_id=mid, lead_id=lead_id, at=_now(), user_name=user).on_conflict_do_nothing())
            self._audit(conn, user, "archive_model", lead_id, {"model_ids": model_ids})

    def restore(self, lead_id: str, user: str) -> list[str]:
        """Bring back a map and what was put away with it. Returns the ids."""
        with self.engine.begin() as conn:
            ids = list(conn.execute(archived_model.delete().where(archived_model.c.lead_id == lead_id)
                                    .returning(archived_model.c.model_id)).scalars())
            if ids:
                self._audit(conn, user, "restore_model", lead_id, {"model_ids": ids})
        return ids

    def archived_lead(self, model_id: str) -> str | None:
        with self.engine.connect() as conn:
            return conn.execute(sa.select(archived_model.c.lead_id)
                                .where(archived_model.c.model_id == model_id)).scalar_one_or_none()

    def list_models(self, archived: bool = False) -> list[dict[str, Any]]:
        """The maps in use, or the ones that were put away."""
        latest = (sa.select(model_version.c.model_id,
                            sa.func.max(model_version.c.number).label("number"))
                  .group_by(model_version.c.model_id).subquery())
        q = (sa.select(model.c.id, model.c.name, model.c.value_stream_id, model.c.created_at,
                       value_stream.c.data.label("value_stream"),
                       model_version.c.id.label("latest_version_id"),
                       model_version.c.number.label("latest_number"),
                       model_version.c.status.label("latest_status"),
                       model_version.c.header.label("latest_header"),
                       archived_model.c.lead_id, archived_model.c.at.label("archived_at"))
             .join(value_stream, value_stream.c.id == model.c.value_stream_id)
             .join(latest, latest.c.model_id == model.c.id)
             .join(model_version, sa.and_(model_version.c.model_id == model.c.id,
                                          model_version.c.number == latest.c.number))
             .outerjoin(archived_model, archived_model.c.model_id == model.c.id)
             .where(archived_model.c.model_id.is_not(None) if archived
                    else archived_model.c.model_id.is_(None))
             .order_by(model.c.created_at.desc()))
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(q).mappings()]

    def get_model(self, model_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(model.select().where(model.c.id == model_id)).mappings().first()
        return dict(row) if row else None

    def create_model(self, value_stream_id: str, name: str, graph: ModelGraph,
                     scope: CharterScope | None, user: str) -> tuple[str, str]:
        """Create a model with its first draft version. Returns (model id, version id)."""
        mid, ver = new_id(), new_id()
        with self.engine.begin() as conn:
            conn.execute(model.insert().values(
                id=mid, value_stream_id=value_stream_id, name=name, created_at=_now()))
            self._insert_version(conn, ver, mid, 1, None, graph, scope, user)
            self._audit(conn, user, "create_model", mid, {"name": name, "version_id": ver})
        return mid, ver

    def create_many(self, maps: list[tuple[str, ValueStream, str, ModelGraph, CharterScope | None]],
                    links: list[StreamLink], user: str) -> None:
        """Several maps, (id, value stream, name, graph, scope), and their links: all or none."""
        with self.engine.begin() as conn:
            for mid, vs, name, graph, scope in maps:
                vid, ver = new_id(), new_id()
                conn.execute(value_stream.insert().values(
                    id=vid, data=vs.model_dump(mode="json"), created_at=_now()))
                conn.execute(model.insert().values(
                    id=mid, value_stream_id=vid, name=name, created_at=_now()))
                self._insert_version(conn, ver, mid, 1, None, graph, scope, user)
                self._audit(conn, user, "create_model", mid, {"name": name, "version_id": ver})
            for link in links:
                conn.execute(stream_link.insert().values(**link.model_dump(mode="json")))
                self._audit(conn, user, "add_stream_link", link.id, link.model_dump(mode="json"))

    # ---- versions --------------------------------------------------------------

    def _insert_version(self, conn: sa.Connection, ver: str, model_id: str, number: int,
                        parent_id: str | None, graph: ModelGraph, scope: CharterScope | None,
                        user: str) -> None:
        conn.execute(model_version.insert().values(
            id=ver, model_id=model_id, number=number, status="draft", parent_id=parent_id,
            header=self._header(graph), scope=scope.model_dump(mode="json") if scope else None,
            created_by=user, created_at=_now(), published_at=None))
        self._write_graph(conn, ver, graph)

    @staticmethod
    def _header(graph: ModelGraph) -> dict[str, Any]:
        dumped = graph.model_dump(mode="json", include=set(_HEADER_FIELDS))
        return {k: dumped[k] for k in _HEADER_FIELDS}

    @staticmethod
    def _write_graph(conn: sa.Connection, ver: str, graph: ModelGraph,
                     previous: ModelGraph | None = None) -> None:
        """Stores the nodes and edges of a version.

        With `previous` (the content the version held before this edit), only the rows
        that were added, changed, moved or removed are written, so an edit to one step of
        a large map does not rewrite the whole map. Without it everything is rewritten.
        """
        def node_row(i: int, n: Any) -> dict[str, Any]:
            return dict(version_id=ver, node_id=n.id, position=i, type=n.type.value, name=n.name,
                        level=getattr(n, "level", None), attributes=n.model_dump(mode="json"))

        def edge_row(i: int, e: Any) -> dict[str, Any]:
            return dict(version_id=ver, edge_id=e.id, position=i, type=e.type.value,
                        source=e.source, target=e.target, attributes=e.model_dump(mode="json"))

        for table, key, items, old_items, row in (
                (node, "node_id", graph.nodes, previous.nodes if previous else None, node_row),
                (edge, "edge_id", graph.edges, previous.edges if previous else None, edge_row)):
            column = table.c[key]
            if old_items is None:
                conn.execute(table.delete().where(table.c.version_id == ver))
                fresh = [row(i, item) for i, item in enumerate(items)]
            else:
                old = {item.id: (i, item) for i, item in enumerate(old_items)}
                kept = {item.id for item in items}
                gone = [item_id for item_id in old if item_id not in kept]
                # Equal content at the same position needs no write.
                stale = [item.id for i, item in enumerate(items)
                         if item.id in old and old[item.id] != (i, item)]
                if gone or stale:
                    conn.execute(table.delete().where(table.c.version_id == ver,
                                                      column.in_(gone + stale)))
                rewrite = set(stale)
                fresh = [row(i, item) for i, item in enumerate(items)
                         if item.id not in old or item.id in rewrite]
            if fresh:
                conn.execute(table.insert(), fresh)

    def _load(self, conn: sa.Connection, row: Any) -> VersionRecord:
        nodes = conn.execute(sa.select(node.c.attributes).where(node.c.version_id == row.id)
                             .order_by(node.c.position)).scalars().all()
        edges = conn.execute(sa.select(edge.c.attributes).where(edge.c.version_id == row.id)
                             .order_by(edge.c.position)).scalars().all()
        graph = ModelGraph.model_validate({**row.header, "nodes": nodes, "edges": edges})
        scope = CharterScope.model_validate(row.scope) if row.scope is not None else None
        return VersionRecord(row.id, row.model_id, row.number, row.status, row.parent_id, graph,
                             scope, row.created_by, row.created_at, row.published_at)

    def get_version(self, version_id: str) -> VersionRecord | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                model_version.select().where(model_version.c.id == version_id)).first()
            return self._load(conn, row) if row else None

    def list_versions(self, model_id: str) -> list[dict[str, Any]]:
        q = (sa.select(model_version.c.id, model_version.c.number, model_version.c.status,
                       model_version.c.parent_id, model_version.c.created_by,
                       model_version.c.created_at, model_version.c.published_at)
             .where(model_version.c.model_id == model_id).order_by(model_version.c.number))
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(q).mappings()]

    def save_draft(self, version_id: str, graph: ModelGraph, scope: CharterScope | None,
                   user: str, operations: list[dict[str, Any]],
                   previous: ModelGraph | None = None) -> bool:
        """Replace the content of a draft. Returns False when the version is not a draft.

        `previous` is the content the caller read before editing; see `_write_graph`.
        """
        with self.engine.begin() as conn:
            updated = conn.execute(
                model_version.update()
                .where(model_version.c.id == version_id, model_version.c.status == "draft")
                .values(header=self._header(graph),
                        scope=scope.model_dump(mode="json") if scope else None))
            if updated.rowcount != 1:
                return False
            self._write_graph(conn, version_id, graph, previous)
            self._audit(conn, user, "edit_version", version_id, {"operations": operations})
        return True

    def publish(self, version_id: str, user: str, analysis: dict[str, Any],
                engine_version: str) -> bool:
        with self.engine.begin() as conn:
            updated = conn.execute(
                model_version.update()
                .where(model_version.c.id == version_id, model_version.c.status == "draft")
                .values(status="published", published_at=_now()))
            if updated.rowcount != 1:
                return False
            header = conn.execute(sa.select(model_version.c.header)
                                  .where(model_version.c.id == version_id)).scalar_one()
            conn.execute(analysis_result.insert().values(
                id=new_id(), version_id=version_id, engine_version=engine_version,
                calendar=header["calendar"], result=analysis, created_at=_now()))
            self._audit(conn, user, "publish_version", version_id, {})
        return True

    def stored_analysis(self, version_id: str) -> dict[str, Any] | None:
        q = (analysis_result.select().where(analysis_result.c.version_id == version_id)
             .order_by(analysis_result.c.created_at.desc()))
        with self.engine.connect() as conn:
            row = conn.execute(q).mappings().first()
        return dict(row) if row else None

    def create_draft_from(self, parent: VersionRecord, user: str) -> str:
        ver = new_id()
        with self.engine.begin() as conn:
            number = conn.execute(
                sa.select(sa.func.max(model_version.c.number))
                .where(model_version.c.model_id == parent.model_id)).scalar_one() + 1
            self._insert_version(conn, ver, parent.model_id, number, parent.id, parent.graph,
                                 parent.scope, user)
            self._audit(conn, user, "create_draft", ver, {"parent_id": parent.id})
        return ver

    # ---- company view: value stream identity and links between streams --------------

    def update_value_stream(self, model_id: str, vs: ValueStream, user: str) -> bool:
        with self.engine.begin() as conn:
            vs_id = conn.execute(sa.select(model.c.value_stream_id)
                                 .where(model.c.id == model_id)).scalar_one_or_none()
            if vs_id is None:
                return False
            conn.execute(value_stream.update().where(value_stream.c.id == vs_id)
                         .values(data=vs.model_dump(mode="json")))
            conn.execute(model.update().where(model.c.id == model_id).values(name=vs.name))
            self._audit(conn, user, "update_value_stream", model_id, {"name": vs.name})
        return True

    def list_links(self) -> list[StreamLink]:
        with self.engine.connect() as conn:
            rows = conn.execute(stream_link.select().order_by(stream_link.c.id)).mappings()
            return [StreamLink.model_validate(dict(r)) for r in rows]

    def add_link(self, link: StreamLink, user: str) -> bool:
        """Returns False when either stream is missing or the same link already exists."""
        with self.engine.begin() as conn:
            known = conn.execute(sa.select(sa.func.count()).select_from(model).where(
                model.c.id.in_([link.from_model_id, link.to_model_id]))).scalar_one()
            dup = conn.execute(sa.select(sa.func.count()).select_from(stream_link).where(
                stream_link.c.from_model_id == link.from_model_id,
                stream_link.c.to_model_id == link.to_model_id,
                stream_link.c.kind == link.kind.value)).scalar_one()
            if known != 2 or dup:
                return False
            conn.execute(stream_link.insert().values(**link.model_dump(mode="json")))
            self._audit(conn, user, "add_stream_link", link.id, link.model_dump(mode="json"))
        return True

    def remove_link(self, link_id: str, user: str) -> bool:
        with self.engine.begin() as conn:
            gone = conn.execute(stream_link.delete().where(stream_link.c.id == link_id))
            if gone.rowcount != 1:
                return False
            self._audit(conn, user, "remove_stream_link", link_id, {})
        return True

    # ---- carriers of a company ----------------------------------------------------------

    @staticmethod
    def _organization_key(name: str) -> str:
        return " ".join(name.casefold().split())

    def get_carriers(self, organization: str) -> tuple[CarrierBook | None, int]:
        with self.engine.connect() as conn:
            row = conn.execute(carrier_book.select().where(
                carrier_book.c.organization_key == self._organization_key(organization))).first()
        return (CarrierBook.model_validate(row.data), row.revision) if row else (None, 0)

    def list_carriers(self) -> list[CarrierBook]:
        with self.engine.connect() as conn:
            return [CarrierBook.model_validate(d) for d in conn.execute(
                sa.select(carrier_book.c.data).order_by(carrier_book.c.organization_key)).scalars()]

    def put_carriers(self, book: CarrierBook, revision: int, user: str) -> bool:
        """Save the list read at `revision`. False when someone saved it in the meantime."""
        key, data = self._organization_key(book.organization), book.model_dump(mode="json")
        with self.engine.begin() as conn:
            if revision == 0:
                statement = (insert(carrier_book).values(
                    organization_key=key, revision=1, data=data).on_conflict_do_nothing())
            else:
                statement = (carrier_book.update().where(
                    carrier_book.c.organization_key == key, carrier_book.c.revision == revision)
                    .values(revision=revision + 1, data=data))
            if conn.execute(statement.returning(carrier_book.c.revision)).first() is None:
                return False
            self._audit(conn, user, "edit_carriers", key, data)
        return True

    # ---- view state (layout is not model data, AP-1) ------------------------------

    def get_view_state(self, model_id: str, view: str, user: str) -> dict[str, Any]:
        q = sa.select(view_state.c.state).where(
            view_state.c.model_id == model_id, view_state.c.view == view,
            view_state.c.user_name == user)
        with self.engine.connect() as conn:
            return conn.execute(q).scalar_one_or_none() or {}

    def put_view_state(self, model_id: str, view: str, user: str, state: dict[str, Any]) -> None:
        with self.engine.begin() as conn:
            conn.execute(view_state.delete().where(
                view_state.c.model_id == model_id, view_state.c.view == view,
                view_state.c.user_name == user))
            conn.execute(view_state.insert().values(
                model_id=model_id, view=view, user_name=user, state=state))

    # ---- acknowledgements (SR-27) ---------------------------------------------------

    def acknowledge(self, model_id: str, rule_id: str, entity_key: str, reason: str,
                    user: str) -> None:
        key = (acknowledgement.c.model_id == model_id, acknowledgement.c.rule_id == rule_id,
               acknowledgement.c.entity_key == entity_key)
        with self.engine.begin() as conn:
            conn.execute(acknowledgement.delete().where(*key))
            conn.execute(acknowledgement.insert().values(
                model_id=model_id, rule_id=rule_id, entity_key=entity_key, reason=reason,
                user_name=user, at=_now()))
            self._audit(conn, user, "acknowledge_warning", model_id,
                        {"rule_id": rule_id, "entity_key": entity_key, "reason": reason})

    def acknowledgements(self, model_id: str) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(acknowledgement.select().where(
                acknowledgement.c.model_id == model_id)).mappings()
            return [dict(r) for r in rows]
