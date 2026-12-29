"""JSON import and export of a model version.

The format carries a version number. An import is all or nothing: an invalid
document is rejected as a whole with the list of problems found.

View state (layout) is not part of the format, because it is not part of the
model.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vsm.domain.carriers import CarrierBook
from vsm.domain.company import LinkKind
from vsm.domain.model import ModelGraph
from vsm.domain.valuestream import CharterScope, ValueStream

FORMAT = "vsm-model"
FORMAT_VERSION = 1


class ExchangeDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: str = Field(pattern=f"^{FORMAT}$")
    format_version: int = Field(ge=1, le=FORMAT_VERSION)
    name: str = Field(min_length=1)
    value_stream: ValueStream
    scope: CharterScope | None = None
    graph: ModelGraph


def export_document(name: str, value_stream: ValueStream, scope: CharterScope | None,
                    graph: ModelGraph) -> dict[str, Any]:
    return ExchangeDocument(format=FORMAT, format_version=FORMAT_VERSION, name=name,
                            value_stream=value_stream, scope=scope,
                            graph=graph).model_dump(mode="json")


def parse_document(data: Any) -> tuple[ExchangeDocument | None, list[str]]:
    """Return the validated document, or None and every problem found."""
    try:
        return ExchangeDocument.model_validate(data), []
    except ValidationError as exc:
        problems = []
        for err in exc.errors():
            where = ".".join(str(p) for p in err["loc"])
            problems.append(f"{where}: {err['msg']}" if where else err["msg"])
        return None, problems


# ---- the whole company: every map and the links between them ---------------------

COMPANY_FORMAT = "vsm-company"


class CompanyStream(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1)  # identifies the stream inside this file only
    document: ExchangeDocument


class CompanyLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_key: str
    to_key: str
    kind: LinkKind
    description: str = ""


class CompanyDocument(BaseModel):
    """Every value stream of a company and how they relate. Also the backup format."""

    model_config = ConfigDict(extra="forbid")

    format: str = Field(pattern=f"^{COMPANY_FORMAT}$")
    format_version: int = Field(ge=1, le=FORMAT_VERSION)
    name: str = Field(min_length=1)
    streams: list[CompanyStream] = Field(max_length=300)
    links: list[CompanyLink] = Field(default=[], max_length=2000)
    carriers: list[CarrierBook] = Field(default=[], max_length=100)  # one per company


def parse_company(data: Any) -> tuple[CompanyDocument | None, list[str]]:
    try:
        doc = CompanyDocument.model_validate(data)
    except ValidationError as exc:
        problems = []
        for err in exc.errors():
            where = ".".join(str(p) for p in err["loc"])
            problems.append(f"{where}: {err['msg']}" if where else err["msg"])
        return None, problems
    keys = [s.key for s in doc.streams]
    problems = []
    if len(keys) != len(set(keys)):
        problems.append("stream keys must be unique")
    for link in doc.links:
        for key in (link.from_key, link.to_key):
            if key not in keys:
                problems.append(f"a link refers to an unknown stream key {key!r}")
        if link.from_key == link.to_key:
            problems.append(f"a link connects stream {link.from_key!r} to itself")
    same = Counter((k.from_key, k.to_key, k.kind) for k in doc.links)
    problems += [f"the link from {a!r} to {b!r} ({kind.value}) is there {n} times"
                 for (a, b, kind), n in same.items() if n > 1]
    return (None, problems) if problems else (doc, [])
