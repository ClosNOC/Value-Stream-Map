"""Write the JSON schema of the API's data types for the front end.

The front end's types are generated from this, never written by hand, so the
two sides cannot drift apart.

    cd backend && uv run python ../scripts/generate-types.py
    cd frontend && npm run generate-types
"""

import json
import pathlib

from pydantic import BaseModel, TypeAdapter

from vsm.api.app import NewModel, VersionBundle
from vsm.domain.carriers import CarrierBook
from vsm.integration.exchange import ExchangeDocument
from vsm.modeling.operations import Operation


class Operations(BaseModel):
    operations: list[Operation]


class Api(BaseModel):
    """Root type: one field per type the front end needs."""

    bundle: VersionBundle
    operations: Operations
    new_model: NewModel
    document: ExchangeDocument
    carriers: CarrierBook


out = pathlib.Path(__file__).parents[1] / "frontend/src/generated/api.schema.json"
out.write_text(json.dumps(TypeAdapter(Api).json_schema(), indent=2) + "\n", encoding="utf-8")
print(f"wrote {out}")
