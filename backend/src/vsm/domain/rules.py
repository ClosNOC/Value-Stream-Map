"""The rule catalogue: every rule with its tag and source citation.

This module holds the catalogue as data. The checks that evaluate each rule
against a model are in vsm.analytics.checks, keyed by rule id.

Tags: S stated in supplied text, F read off a supplied figure, P provisional,
X extension by this project. Citations use the convention of
docs/MetricDictionary.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Tag(StrEnum):
    S = "S"
    F = "F"
    P = "P"
    X = "X"


class Severity(StrEnum):
    ERROR = "error"  # the model cannot be published while this holds
    WARNING = "warning"  # a guideline; can be acknowledged with a reason [INTRO p.4]
    INFO = "info"


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: Severity
    tag: Tag
    citation: str | None
    spec: str  # where the rule is specified in docs/

    def __post_init__(self) -> None:
        if self.tag in (Tag.S, Tag.F) and not self.citation:
            raise ValueError(f"rule {self.id}: an S or F rule needs a citation")


CATALOGUE: tuple[Rule, ...] = (
    Rule("M1", "The map has no information flow", Severity.WARNING, Tag.S, "[CH1 p.5, p.11]",
         "backend/src/vsm/analytics/checks.py"),
    Rule("M2", "The map shows exactly one customer", Severity.ERROR, Tag.F, "[FIG 1.2]",
         "backend/src/vsm/analytics/checks.py"),
    Rule("M3", "An activity lacks lead time, process time or %C&A", Severity.WARNING, Tag.S,
         "[CH1 p.13-14]", "backend/src/vsm/analytics/checks.py"),
    Rule("M4", "The map has more process blocks than the warning threshold", Severity.WARNING,
         Tag.S, "[CH1 p.11]", "backend/src/vsm/analytics/checks.py"),
    Rule("B1", "Process time exceeds lead time", Severity.WARNING, Tag.P, None,
         "backend/src/vsm/analytics/checks.py"),
    Rule("N1", "More time is marked as fixed than the step takes", Severity.WARNING, Tag.X, None,
         "MetricDictionary.md section 8.10"),
    Rule("N2", "More time is marked as value than the step takes", Severity.WARNING, Tag.X, None,
         "MetricDictionary.md section 8.15"),
    Rule("S1", "The first or last activity does not match the charter's first or last step",
         Severity.WARNING, Tag.S, "[CH2 p.7]", "backend/src/vsm/analytics/checks.py"),
    Rule("S3", "A step name is not in verb-plus-noun form", Severity.WARNING, Tag.S, "[CH2 p.7]",
         "backend/src/vsm/analytics/checks.py"),
    Rule("D1", "The demand rate in the title block differs from the charter's", Severity.WARNING,
         Tag.F, "[FIG 1.2, FIG 2.2]", "MetricDictionary.md section 3, Demand rate"),
    Rule("G4", "An activity is not on a path from the request to the delivery", Severity.WARNING,
         Tag.X, None, "backend/src/vsm/analytics/checks.py"),
    Rule("G5", "The work flow has a cycle with no rework edge", Severity.ERROR, Tag.X, None,
         "backend/src/vsm/analytics/checks.py"),
    Rule("G6", "Branch shares do not sum to 1", Severity.WARNING, Tag.X, None,
         "backend/src/vsm/analytics/checks.py"),
    Rule("G8", "A lower-level model has no identifiable entry or exit", Severity.WARNING, Tag.X,
         None, "backend/src/vsm/analytics/checks.py"),
    Rule("G9", "A parallel split has no matching join", Severity.WARNING, Tag.X, None,
         "backend/src/vsm/analytics/checks.py"),
    Rule("G10", "Consecutive activities use different units of work with no conversion",
         Severity.WARNING, Tag.X, None, "backend/src/vsm/analytics/checks.py"),
    Rule("G11", "An activity with several outgoing work flows has no split mode", Severity.WARNING,
         Tag.X, None, "backend/src/vsm/analytics/checks.py"),
    Rule("H1", "Entered metrics disagree with the roll-up of the lower-level model",
         Severity.WARNING, Tag.X, None, "backend/src/vsm/analytics/checks.py"),
)

RULES: dict[str, Rule] = {r.id: r for r in CATALOGUE}

if len(RULES) != len(CATALOGUE):  # pragma: no cover - guards the catalogue itself
    raise RuntimeError("duplicate rule id in the catalogue")


@dataclass(frozen=True)
class Issue:
    """One firing of a rule on a model."""

    rule_id: str
    message: str
    entity_ids: tuple[str, ...] = ()

    @property
    def rule(self) -> Rule:
        return RULES[self.rule_id]
