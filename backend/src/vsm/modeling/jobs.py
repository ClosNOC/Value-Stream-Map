"""The job interface for long-running analysis.

Defined and not used yet, for when simulation and optimization
arrive. A job always runs against a frozen model version and records
everything needed to reproduce it. Callers depend on this interface, so a job
can later move to a separate worker without changing them.

Nothing implements this protocol yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class JobRequest:
    kind: str  # for example "simulation" or "optimization"
    version_id: str  # the frozen model version the job reads
    parameters: dict[str, Any] = field(default_factory=dict)
    seed: int | None = None
    requested_by: str = "local"


@dataclass(frozen=True)
class JobRecord:
    id: str
    request: JobRequest
    status: JobStatus
    engine_version: str
    submitted_at: datetime
    finished_at: datetime | None = None
    result: dict[str, Any] | None = None  # kind Simulated, or change sets; never model data
    error: str | None = None


class JobRunner(Protocol):
    def submit(self, request: JobRequest) -> JobRecord: ...

    def get(self, job_id: str) -> JobRecord | None: ...

    def cancel(self, job_id: str) -> JobRecord: ...
