"""Value types: durations with units, calendars, rates, and provenance.

Specification: docs/MetricDictionary.md section 4, docs/FileFormat.md
Nothing here is stored as a bare number: every duration carries its unit and
every entered value carries where it came from.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SMALLEST, LARGEST = 1e-9, 1e9


class Strict(BaseModel):
    """Base for domain values: unknown fields are an error, not silently dropped."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    @field_validator("*")
    @classmethod
    def _number_people_can_mean(cls, value: Any) -> Any:
        """Refuses numbers so large or small that a calculation with them would overflow."""
        if isinstance(value, int | float) and value and not SMALLEST <= abs(value) <= LARGEST:
            raise ValueError("this number is too large or too small")
        return value


class TimeUnit(StrEnum):
    MINUTE = "min"
    HOUR = "h"
    DAY = "day"


class Calendar(Strict):
    """Working-time calendar used to convert between units (SR-29).

    The default of 8 hours per day is tagged F: it reproduces Figures 1.2 and
    1.4, and no supplied text states it.
    """

    hours_per_day: float = Field(default=8.0, gt=0, le=24)
    days_per_week: float = Field(default=5.0, gt=0, le=7)
    note: str | None = None

    @property
    def minutes_per_day(self) -> float:
        return self.hours_per_day * 60.0


class Duration(Strict):
    value: float = Field(ge=0)
    unit: TimeUnit

    def minutes(self, calendar: Calendar) -> float:
        return to_minutes(self.value, self.unit, calendar)


def to_minutes(value: float, unit: TimeUnit, calendar: Calendar) -> float:
    if unit is TimeUnit.MINUTE:
        return value
    if unit is TimeUnit.HOUR:
        return value * 60.0
    return value * calendar.minutes_per_day


def from_minutes(minutes: float, unit: TimeUnit, calendar: Calendar) -> float:
    if unit is TimeUnit.MINUTE:
        return minutes
    if unit is TimeUnit.HOUR:
        return minutes / 60.0
    return minutes / calendar.minutes_per_day


class Source(StrEnum):
    """Where an entered value came from (SR-13; sample finding 4)."""

    DIRECT_OBSERVATION = "DirectObservation"
    SYSTEM_DATA = "SystemData"
    TEAM_ESTIMATE = "TeamEstimate"
    ASSUMPTION = "Assumption"
    DERIVED = "Derived"


class Provenance(Strict):
    source: Source = Source.TEAM_ESTIMATE
    observer: str | None = None
    observed_on: date | None = None
    note: str | None = None
    derived_from: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _derived_names_its_inputs(self) -> Provenance:
        if self.source is Source.DERIVED and not self.derived_from:
            raise ValueError("a Derived value must record what it was derived from")
        return self


class MeasuredDuration(Duration):
    """A duration entered by people: kind Observed, with provenance and an optional range."""

    provenance: Provenance = Field(default_factory=Provenance)
    minimum: float | None = Field(default=None, ge=0)
    maximum: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _range_brackets_typical(self) -> MeasuredDuration:
        if self.minimum is not None and self.minimum > self.value:
            raise ValueError("minimum is greater than the typical value")
        if self.maximum is not None and self.maximum < self.value:
            raise ValueError("maximum is less than the typical value")
        return self


class MeasuredPercent(Strict):
    """A percentage entered by people, 0 to 100 (used for %C&A)."""

    percent: float = Field(ge=0, le=100)
    provenance: Provenance = Field(default_factory=Provenance)

    @property
    def ratio(self) -> float:
        return self.percent / 100.0


class Period(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class DemandVariation(StrEnum):
    REGULAR = "Regular"
    ERRATIC = "Erratic"


class DemandRate(Strict):
    """Volume of incoming work per period [CH2 p.7]. Unit of work and period are mandatory (S2)."""

    quantity: float = Field(ge=0)
    unit_of_work: str = Field(min_length=1)
    period: Period
    variation: DemandVariation | None = None
    minimum: float | None = Field(default=None, ge=0)
    maximum: float | None = Field(default=None, ge=0)
    note: str | None = None
