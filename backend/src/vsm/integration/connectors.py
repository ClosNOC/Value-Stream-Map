"""Extension point for data connectors.

Defined, with no connectors yet (enterprise
systems, workflow applications, event logs, process mining, telemetry).

A connector supplies evidence. It never writes into a model version: what it
returns is recorded beside observed values with its provenance, and people
decide what enters a draft.

Nothing implements this protocol yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class Evidence:
    """One value offered by an outside source for one attribute of one entity."""

    entity_ref: str  # how the source identifies the activity, queue or system
    attribute: str  # for example "lead_time" or "queue.count"
    value: float
    unit: str
    observed_from: datetime | None = None
    observed_to: datetime | None = None
    sample_size: int | None = None
    detail: dict[str, Any] = field(default_factory=dict)


class DataConnector(Protocol):
    name: str

    def describe(self) -> dict[str, Any]:
        """What the connector reads and what it needs to be configured."""
        ...

    def fetch(self, configuration: dict[str, Any]) -> list[Evidence]:
        """Read from the source. Must not modify the source or any model."""
        ...
