"""Value stream identity and the charter's scope section.

Only the scope section and the target conditions of a charter are kept (docs/FileFormat.md).
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from vsm.domain.quantities import DemandRate, Strict


class ValueStreamKind(StrEnum):
    CUSTOMER_FACING = "CustomerFacing"  # delivers to an external customer [CH1 p.2]
    VALUE_ENABLING = "ValueEnabling"  # support stream, internal customer [CH1 p.2]


class ValueStream(Strict):
    """A request and a deliverable define a value stream [CH1 p.2] (invariant V1)."""

    name: str = Field(min_length=1)
    kind: ValueStreamKind = ValueStreamKind.CUSTOMER_FACING
    request: str = Field(min_length=1)
    deliverable: str = Field(min_length=1)
    customer: str = Field(min_length=1)
    champion: str | None = None
    segment_of: str | None = None


class Coverage(StrEnum):
    FULL = "Full"
    SEGMENT = "Segment"
    EXTENDED = "Extended"


class TriggerKind(StrEnum):
    CUSTOMER_DECISION = "CustomerDecision"
    EXTERNAL_OCCURRENCE = "ExternalOccurrence"
    SCHEDULED_ACTIVITY = "ScheduledActivity"
    OTHER = "Other"


class Trigger(Strict):
    kind: TriggerKind = TriggerKind.CUSTOMER_DECISION
    description: str = ""


class BoundaryCategory(StrEnum):
    FINANCIAL = "Financial"
    SYSTEMS = "Systems"
    CUSTOMER_OR_MARKET = "CustomerOrMarket"
    STAFFING_OR_ORGANIZATIONAL = "StaffingOrOrganizational"
    PHYSICAL = "Physical"
    POLICY = "Policy"


class Boundary(Strict):
    """Something the team is not authorized to change [CH2 p.7-8]."""

    category: BoundaryCategory
    statement: str = Field(min_length=1)


class Direction(StrEnum):
    REDUCE = "Reduce"
    INCREASE = "Increase"


def percent_improvement(baseline: float, target: float) -> float:
    """|Y - X| / X * 100 [FIG 2.2; CH2 p.8-9]."""
    if baseline == 0:
        raise ValueError("percentage improvement needs a non-zero baseline")
    return abs(target - baseline) / abs(baseline) * 100.0


class TargetCondition(Strict):
    """'Reduce or increase a defined metric from X to Y (Z% improvement)' [FIG 2.2]."""

    metric: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    direction: Direction
    baseline: float | None = None
    target: float | None = None
    percent_improvement: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _t1_t2(self) -> TargetCondition:
        has_pair = self.baseline is not None and self.target is not None
        if not has_pair and self.percent_improvement is None:
            raise ValueError(
                "a target condition needs a baseline and target, or a percentage improvement"
            )
        if has_pair:
            if self.direction is Direction.REDUCE and self.target > self.baseline:
                raise ValueError("direction is Reduce but the target is above the baseline")
            if self.direction is Direction.INCREASE and self.target < self.baseline:
                raise ValueError("direction is Increase but the target is below the baseline")
            if self.baseline != 0:
                derived = percent_improvement(self.baseline, self.target)
                if self.percent_improvement is None:
                    self.percent_improvement = derived
                elif abs(self.percent_improvement - derived) > 0.05:
                    raise ValueError(
                        "percentage improvement does not agree with baseline and target "
                        f"(expected {derived:.1f}%)"
                    )
        return self


class CharterScope(Strict):
    coverage: Coverage = Coverage.FULL
    parent_value_stream: str | None = None
    included_conditions: list[str] = Field(default_factory=list)
    excluded_conditions: list[str] = Field(default_factory=list)
    selection_criteria: str | None = None
    demand_rate: DemandRate | None = None
    trigger: Trigger | None = None
    first_step: str | None = None
    last_step: str | None = None
    boundaries: list[Boundary] = Field(default_factory=list)
    improvement_time_frame_months: float | None = Field(default=None, gt=0)
    target_conditions: list[TargetCondition] = Field(default_factory=list)

    @model_validator(mode="after")
    def _segment_names_parent(self) -> CharterScope:
        if self.coverage is Coverage.SEGMENT and not self.parent_value_stream:
            raise ValueError("a segment names the value stream it is part of")
        return self
