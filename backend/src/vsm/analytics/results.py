"""Result types of the analytical engine.

Every calculated value comes with an explanation: the formula, the inputs and
their kinds, the assumptions, and a source citation or extension tag. A value that cannot be produced is reported as incomplete or not
computable with the reason; nothing is defaulted.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from pydantic import BaseModel

from vsm.domain.quantities import Calendar


class ResultState(StrEnum):
    VALUE = "value"
    INCOMPLETE = "incomplete"
    NOT_COMPUTABLE = "notComputable"


class ResultKind(StrEnum):
    OBSERVED = "Observed"
    CALCULATED = "Calculated"
    SIMULATED = "Simulated"
    INTERPRETED = "Interpreted"


class Input(BaseModel):
    entity_id: str
    attribute: str
    value: float | None
    unit: str | None
    kind: ResultKind
    source: str | None = None


class Explanation(BaseModel):
    formula_id: str
    formula: str
    inputs: list[Input]
    assumptions: list[str]


class MetricResult(BaseModel):
    id: str
    label: str
    tag: str  # S, F, P or X
    citation: str | None
    spec: str
    kind: ResultKind = ResultKind.CALCULATED
    graph_derived: bool = False
    scope_id: str | None = None  # activity id for per-activity metrics, else None
    state: ResultState
    value: float | None = None  # unrounded
    unit: str | None = None
    display: str | None = None  # rounded, for display only
    reason: str | None = None
    entity_ids: list[str] = []
    explanation: Explanation | None = None


class IssueResult(BaseModel):
    rule_id: str
    title: str
    severity: str
    tag: str
    citation: str | None
    spec: str
    message: str
    entity_ids: list[str]


class Shown(BaseModel):
    value: float
    unit: str
    display: str


class ActivityValues(BaseModel):
    """Effective metric values of one activity: entered, or rolled up from its children."""

    activity_id: str
    rolled_up: bool
    lead_time: Shown | None
    process_time: Shown | None
    percent_complete_accurate: Shown | None


class Analysis(BaseModel):
    engine_version: str
    calendar: Calendar
    structure: str  # serial | graph | notComputable | empty
    rework_present: bool
    source_metrics: list[MetricResult]
    extension_metrics: list[MetricResult]
    activity_metrics: list[MetricResult]
    activity_values: list[ActivityValues]
    issues: list[IssueResult]


def round_half_up(value: float, places: int) -> Decimal:
    return Decimal(repr(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def show_percent(value: float) -> str:
    """One decimal place, as in the source figures. A ratio that is not zero but would
    show as 0.0% is given to three significant figures instead (X: MetricDictionary §4)."""
    shown = round_half_up(value, 1)
    if value > 0 and shown == 0:
        return f"{format(Decimal(f'{value:.3g}'), 'f')}%"
    return f"{shown}%"


_UNIT_LABEL = {"min": "min", "h": "h", "day": "days"}


def show_duration(value: float, unit: str) -> str:
    text = format(round_half_up(value, 2).normalize(), "f")
    return f"{text} {_UNIT_LABEL.get(unit, unit)}"


def show_count(value: float, unit: str | None) -> str:
    text = format(round_half_up(value, 2).normalize(), "f")
    return f"{text} {unit}" if unit else text
