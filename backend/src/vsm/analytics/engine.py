"""The deterministic metric engine.

A pure function from a model version to results. It makes no call to any AI
service and has no dependency on the agent module.

Specification: docs/MetricDictionary.md. Section numbers in the code refer to
that document.
"""

from __future__ import annotations

from collections import Counter

from vsm.analytics.checks import run_checks
from vsm.analytics.reduction import Agg, Reduction, reduce_scope
from vsm.analytics.results import (
    ActivityValues,
    Analysis,
    Explanation,
    Input,
    IssueResult,
    MetricResult,
    ResultKind,
    ResultState,
    Shown,
    show_count,
    show_duration,
    show_percent,
)
from vsm.domain.model import Activity, EdgeType, MetricOrigin, ModelGraph
from vsm.domain.quantities import TimeUnit, from_minutes
from vsm.domain.valuestream import CharterScope

ENGINE_VERSION = "0.1.0"

_FIG = "[FIG 1.2, FIG 1.4]"
_SPEC3 = "MetricDictionary.md section 3"
_SPEC8 = "MetricDictionary.md section 8.2"
_SPEC9 = "MetricDictionary.md section 9"


class _Context:
    """Effective metric values of every activity, with roll-up from lower levels."""

    def __init__(self, model: ModelGraph) -> None:
        self.model = model
        self.cal = model.calendar
        self.leaves: dict[str, Agg] = {}
        self.rolled: dict[str, Reduction] = {}
        for a in sorted(model.activities(), key=lambda a: -a.level):
            self.leaves[a.id] = self._leaf(a)

    def _leaf(self, a: Activity) -> Agg:
        children = self.model.children_of(a.id)
        if a.metric_origin is MetricOrigin.ROLLED_UP and children:
            r = reduce_scope(self.model, children, self.leaves)
            self.rolled[a.id] = r
            if r.agg is None:
                me = frozenset({a.id})
                return Agg(None, None, None, None, me, me, me)
            g = r.agg
            return Agg(g.lead, g.work, g.work, g.quality,
                       g.missing_lead, g.missing_process, g.missing_quality)
        lead = a.lead_time.minutes(self.cal) if a.lead_time else None
        proc = a.process_time.minutes(self.cal) if a.process_time else None
        qual = a.percent_complete_accurate.ratio if a.percent_complete_accurate else None
        me = frozenset({a.id})
        return Agg(lead, proc, proc, qual,
                   frozenset() if lead is not None else me,
                   frozenset() if proc is not None else me,
                   frozenset() if qual is not None else me)

    def child_rollup(self, a: Activity) -> Reduction | None:
        """Roll-up of an activity's children, whether or not the activity uses it."""
        children = self.model.children_of(a.id)
        if not children:
            return None
        if a.id not in self.rolled:
            self.rolled[a.id] = reduce_scope(self.model, children, self.leaves)
        return self.rolled[a.id]


def _common_unit(scope: list[Activity], attr: str, fallback: TimeUnit) -> TimeUnit:
    units = [getattr(a, attr).unit for a in scope if getattr(a, attr) is not None]
    return Counter(units).most_common(1)[0][0] if units else fallback


def _inputs(ctx: _Context, scope: list[Activity], attr: str) -> list[Input]:
    out: list[Input] = []
    for a in scope:
        rolled = a.metric_origin is MetricOrigin.ROLLED_UP and bool(ctx.model.children_of(a.id))
        leaf = ctx.leaves[a.id]
        if attr == "lead_time":
            minutes, entered = leaf.lead, a.lead_time
        elif attr == "process_time":
            minutes, entered = leaf.work, a.process_time
        else:
            entered = a.percent_complete_accurate
            pct = leaf.quality * 100 if leaf.quality is not None else None
            out.append(Input(
                entity_id=a.id, attribute=attr, value=pct, unit="%",
                kind=ResultKind.CALCULATED if rolled else ResultKind.OBSERVED,
                source="RolledUpFromChildren" if rolled
                else (entered.provenance.source.value if entered else None)))
            continue
        if rolled or entered is None:
            out.append(Input(entity_id=a.id, attribute=attr, value=minutes, unit="min",
                             kind=ResultKind.CALCULATED if rolled else ResultKind.OBSERVED,
                             source="RolledUpFromChildren" if rolled else None))
        else:
            out.append(Input(entity_id=a.id, attribute=attr, value=entered.value,
                             unit=entered.unit.value, kind=ResultKind.OBSERVED,
                             source=entered.provenance.source.value))
    return out


def _calendar_note(ctx: _Context) -> str:
    return f"Working-time calendar: {ctx.cal.hours_per_day:g} hours per day"


def _metric(mid: str, label: str, *, tag: str, citation: str | None, spec: str,
            graph: bool, scope_id: str | None = None) -> dict:
    return dict(id=mid, label=label, tag=tag, citation=citation, spec=spec,
                graph_derived=graph, scope_id=scope_id)


def _incomplete(base: dict, what: str, missing: frozenset[str], expl: Explanation) -> MetricResult:
    return MetricResult(**base, state=ResultState.INCOMPLETE,
                        reason=f"{what} is missing on {len(missing)} activit"
                               f"{'y' if len(missing) == 1 else 'ies'}",
                        entity_ids=sorted(missing), explanation=expl)


def _not_computable(base: dict, reason: str, entities: tuple[str, ...] = ()) -> MetricResult:
    return MetricResult(**base, state=ResultState.NOT_COMPUTABLE, reason=reason,
                        entity_ids=list(entities))


def _summary(ctx: _Context, scope: list[Activity], red: Reduction) -> tuple[list[MetricResult], list[MetricResult]]:
    """The four source summary metrics (section 3) and the graph-derived values (section 9)."""
    lt_unit = _common_unit(scope, "lead_time", TimeUnit.DAY)
    pt_unit = _common_unit(scope, "process_time", TimeUnit.MINUTE)
    cal_note = _calendar_note(ctx)
    rework_note = ["Rework edges are present and are not reflected"] if red.rework_edge_ids else []

    src = {
        "lt": _metric("TOTAL_LT", "Total lead time", tag="F", citation=_FIG, spec=_SPEC3, graph=False),
        "pt": _metric("TOTAL_PT", "Total process time", tag="F", citation=_FIG, spec=_SPEC3, graph=False),
        "ar": _metric("ACTIVITY_RATIO", "Activity ratio", tag="F", citation=_FIG, spec=_SPEC3, graph=False),
        "pca": _metric("ROLLED_PCA", "Rolled %C&A", tag="F", citation=_FIG, spec=_SPEC3, graph=False),
    }
    gr = {
        "lt": _metric("E2E_LT_GRAPH", "End-to-end lead time (graph-derived)", tag="X", citation=None, spec=_SPEC9, graph=True),
        "work": _metric("WORK_CONTENT_GRAPH", "Work content (graph-derived)", tag="X", citation=None, spec=_SPEC9, graph=True),
        "ar": _metric("ACTIVITY_RATIO_GRAPH", "Activity ratio (graph-derived)", tag="X", citation=None, spec=_SPEC9, graph=True),
        "pca": _metric("ROLLED_PCA_GRAPH", "Rolled %C&A (graph-derived)", tag="X", citation=None, spec=_SPEC9, graph=True),
    }

    if red.agg is None:
        problem = red.problem or "not computable"
        keys = src if red.serial else {**src}
        source = [_not_computable(b, problem, red.problem_entities) for b in keys.values()]
        graph = [] if red.serial else [_not_computable(b, problem, red.problem_entities) for b in gr.values()]
        return source, graph

    agg = red.agg
    serial = red.serial
    rule = ("Serial model: sums and product over all activities" if serial else
            "Graph rules: series sum; parallel section takes the longest branch; "
            "branching section is share-weighted (provisional)")

    def lead(base: dict) -> MetricResult:
        expl = Explanation(
            formula_id=base["id"],
            formula="Sum of lead time over all activities" if serial
            else "Lead time of the model reduced by the graph rules",
            inputs=_inputs(ctx, scope, "lead_time"), assumptions=[cal_note, rule, *rework_note])
        if agg.lead is None:
            return _incomplete(base, "Lead time", agg.missing_lead, expl)
        v = from_minutes(agg.lead, lt_unit, ctx.cal)
        return MetricResult(**base, state=ResultState.VALUE, value=v, unit=lt_unit.value,
                            display=show_duration(v, lt_unit.value), explanation=expl)

    def work(base: dict) -> MetricResult:
        expl = Explanation(
            formula_id=base["id"],
            formula="Sum of process time over all activities" if serial
            else "Process time of all work performed for one item",
            inputs=_inputs(ctx, scope, "process_time"), assumptions=[cal_note, rule, *rework_note])
        if agg.work is None:
            return _incomplete(base, "Process time", agg.missing_process, expl)
        v = from_minutes(agg.work, pt_unit, ctx.cal)
        return MetricResult(**base, state=ResultState.VALUE, value=v, unit=pt_unit.value,
                            display=show_duration(v, pt_unit.value), explanation=expl)

    def ratio(base: dict) -> MetricResult:
        numerator = agg.work if serial else agg.critical
        expl = Explanation(
            formula_id=base["id"],
            formula="Total process time / total lead time x 100, both in minutes" if serial
            else "Critical-path process time / end-to-end lead time x 100, both in minutes",
            inputs=[
                Input(entity_id="model", attribute="process_time_minutes", value=numerator,
                      unit="min", kind=ResultKind.CALCULATED),
                Input(entity_id="model", attribute="lead_time_minutes", value=agg.lead,
                      unit="min", kind=ResultKind.CALCULATED),
            ],
            assumptions=[cal_note, rule, "This is not a value-added ratio "
                         "(MetricDictionary.md section 7)", *rework_note])
        missing = agg.missing_lead | agg.missing_process
        if numerator is None or agg.lead is None:
            return _incomplete(base, "Lead time or process time", missing, expl)
        if agg.lead == 0:
            return _not_computable(base, "total lead time is zero")
        v = numerator / agg.lead * 100.0
        return MetricResult(**base, state=ResultState.VALUE, value=v, unit="%",
                            display=show_percent(v), explanation=expl)

    def quality(base: dict) -> MetricResult:
        expl = Explanation(
            formula_id=base["id"],
            formula="Product of %C&A over all activities x 100" if serial
            else "%C&A of the model reduced by the graph rules",
            inputs=_inputs(ctx, scope, "percent_complete_accurate"),
            assumptions=[rule, "A missing %C&A is never treated as 100%", *rework_note])
        if agg.quality is None:
            return _incomplete(base, "%C&A", agg.missing_quality, expl)
        v = agg.quality * 100.0
        return MetricResult(**base, state=ResultState.VALUE, value=v, unit="%",
                            display=show_percent(v), explanation=expl)

    if serial:
        return [lead(src["lt"]), work(src["pt"]), ratio(src["ar"]), quality(src["pca"])], []
    why = ("the model has parallel or branching work flow; the source formulas apply to a "
           "serial model only. See the graph-derived values")
    source = [_not_computable(b, why) for b in src.values()]
    return source, [lead(gr["lt"]), work(gr["work"]), ratio(gr["ar"]), quality(gr["pca"])]


def _time_composition(ctx: _Context, scope: list[Activity], red: Reduction) -> list[MetricResult]:
    """Per-activity extension metrics of section 8.2: non-process time and lead-time share."""
    out: list[MetricResult] = []
    total_lead = red.agg.lead if red.agg else None
    for a in scope:
        leaf = ctx.leaves[a.id]
        unit = a.lead_time.unit if a.lead_time else TimeUnit.HOUR
        base = _metric("NON_PROCESS_TIME", "Non-process time", tag="X", citation=None,
                       spec=_SPEC8, graph=False, scope_id=a.id)
        expl = Explanation(
            formula_id="NON_PROCESS_TIME", formula="Lead time - process time, in the same unit",
            inputs=[Input(entity_id=a.id, attribute="lead_time", value=leaf.lead, unit="min",
                          kind=ResultKind.OBSERVED),
                    Input(entity_id=a.id, attribute="process_time", value=leaf.work, unit="min",
                          kind=ResultKind.OBSERVED)],
            assumptions=[_calendar_note(ctx), "Non-process time is not labelled waste"])
        if leaf.lead is None or leaf.work is None:
            out.append(MetricResult(**base, state=ResultState.INCOMPLETE,
                                    reason="lead time or process time is missing",
                                    entity_ids=[a.id], explanation=expl))
        else:
            v = from_minutes(leaf.lead - leaf.work, unit, ctx.cal)
            out.append(MetricResult(**base, state=ResultState.VALUE, value=v, unit=unit.value,
                                    display=show_duration(v, unit.value), explanation=expl))

        base = _metric("LEAD_TIME_SHARE", "Lead-time share", tag="X", citation=None,
                       spec=_SPEC8, graph=False, scope_id=a.id)
        expl = Explanation(
            formula_id="LEAD_TIME_SHARE", formula="Activity lead time / end-to-end lead time x 100",
            inputs=[Input(entity_id=a.id, attribute="lead_time", value=leaf.lead, unit="min",
                          kind=ResultKind.OBSERVED),
                    Input(entity_id="model", attribute="lead_time_minutes", value=total_lead,
                          unit="min", kind=ResultKind.CALCULATED)],
            assumptions=[_calendar_note(ctx)])
        if leaf.lead is None or not total_lead:
            out.append(MetricResult(**base, state=ResultState.INCOMPLETE,
                                    reason="end-to-end lead time is not available",
                                    entity_ids=[a.id], explanation=expl))
        else:
            v = leaf.lead / total_lead * 100.0
            out.append(MetricResult(**base, state=ResultState.VALUE, value=v, unit="%",
                                    display=show_percent(v), explanation=expl))
    return out


_SPEC83 = "MetricDictionary.md section 8.3"


def _demand_shares(model: ModelGraph, scope: list[Activity]) -> dict[str, float | None]:
    """Fraction of incoming items that reaches each activity. First pass only: no rework."""
    from vsm.analytics.reduction import work_graph
    from vsm.domain.model import JoinMode, SplitMode
    import networkx as nx

    g, _ = work_graph(model, scope)
    by_id = {a.id: a for a in scope}
    if not nx.is_directed_acyclic_graph(g):
        return {a.id: None for a in scope}
    share: dict[str, float | None] = {}
    for n in nx.topological_sort(g):
        incoming = []
        for u in g.predecessors(n):
            if share[u] is None:
                incoming.append(None)
            elif by_id[u].split_mode is SplitMode.ONE_OF and g.out_degree(u) > 1:
                s = g.edges[u, n].get("share")
                incoming.append(None if s is None else share[u] * s)
            else:
                incoming.append(share[u])
        if not incoming:
            share[n] = 1.0
        elif any(x is None for x in incoming):
            share[n] = None
        elif by_id[n].join_mode is JoinMode.ALL:
            share[n] = max(incoming)  # parallel branches carry the same items
        else:
            share[n] = min(1.0, sum(incoming))
    return share


def _convert_units(model: ModelGraph, quantity: float, from_unit: str, to_unit: str) -> float | None:
    if from_unit.casefold() == to_unit.casefold():
        return quantity
    for c in model.unit_conversions:
        if c.factor is None:
            continue
        if (c.from_unit.casefold(), c.to_unit.casefold()) == (from_unit.casefold(), to_unit.casefold()):
            return quantity * c.factor
        if (c.to_unit.casefold(), c.from_unit.casefold()) == (from_unit.casefold(), to_unit.casefold()):
            return quantity / c.factor
    return None


_PER_YEAR = {"day": None, "week": 52.0, "month": 12.0, "quarter": 4.0, "year": 1.0}


def _per_period(ctx: _Context, quantity: float, period: str, to_period: str) -> float:
    def per_year(p: str) -> float:
        return ctx.cal.days_per_week * 52.0 if p == "day" else _PER_YEAR[p]
    return quantity * per_year(period) / per_year(to_period)


def _utilization(ctx: _Context, scope_acts: list[Activity],
                 scope: CharterScope | None) -> list[MetricResult]:
    """Utilization of activities that state a throughput limit (section 8.3)."""
    limited = [a for a in scope_acts if a.throughput_limit is not None]
    if not limited:
        return []
    demand = (scope.demand_rate if scope and scope.demand_rate else None) \
        or ctx.model.title_block.demand_rate
    shares = _demand_shares(ctx.model, scope_acts)
    out = []
    for a in limited:
        limit = a.throughput_limit
        base = _metric("UTILIZATION", "Utilization of the stated capacity", tag="X", citation=None,
                       spec=_SPEC83, graph=False, scope_id=a.id)
        inputs = [Input(entity_id=a.id, attribute="throughput_limit", value=limit.quantity,
                        unit=f"{limit.unit_of_work}/{limit.period.value}", kind=ResultKind.OBSERVED)]
        expl = Explanation(
            formula_id="UTILIZATION",
            formula="Demand reaching the activity / throughput limit x 100",
            inputs=inputs,
            assumptions=["Demand reaching an activity is the demand rate times the branch shares "
                         "on the way to it; rework is not included",
                         f"Periods are converted with {ctx.cal.days_per_week:g} working days per week"])
        if demand is None:
            out.append(MetricResult(**base, state=ResultState.INCOMPLETE,
                                    reason="no demand rate is recorded for this value stream",
                                    entity_ids=[a.id], explanation=expl))
            continue
        inputs.append(Input(entity_id="model", attribute="demand_rate", value=demand.quantity,
                            unit=f"{demand.unit_of_work}/{demand.period.value}",
                            kind=ResultKind.OBSERVED))
        share = shares.get(a.id)
        if share is None:
            out.append(MetricResult(**base, state=ResultState.INCOMPLETE,
                                    reason="a branch share on the way to this activity is missing",
                                    entity_ids=[a.id], explanation=expl))
            continue
        inputs.append(Input(entity_id=a.id, attribute="share_of_demand", value=share, unit=None,
                            kind=ResultKind.CALCULATED))
        reaching = _convert_units(ctx.model, demand.quantity * share, demand.unit_of_work,
                                  limit.unit_of_work)
        if reaching is None:
            out.append(MetricResult(
                **base, state=ResultState.INCOMPLETE, entity_ids=[a.id], explanation=expl,
                reason=f"demand is in {demand.unit_of_work} and the limit in "
                       f"{limit.unit_of_work}, with no conversion between them"))
            continue
        reaching = _per_period(ctx, reaching, demand.period.value, limit.period.value)
        if limit.quantity == 0:
            out.append(_not_computable(base, "the throughput limit is zero", (a.id,)))
            continue
        v = reaching / limit.quantity * 100.0
        out.append(MetricResult(**base, state=ResultState.VALUE, value=v, unit="%",
                                display=show_percent(v), explanation=expl))
    return out


def _queued_items(model: ModelGraph, scope: list[Activity]) -> MetricResult:
    base = _metric("TOTAL_QUEUED_ITEMS", "Total queued items", tag="X", citation=None,
                   spec=_SPEC8, graph=False)
    ids = {a.id for a in scope}
    queues = [e for e in model.edges
              if e.type is EdgeType.WORK_FLOW and e.queue and e.queue.count is not None
              and (e.source in ids or e.target in ids)]
    inputs = [Input(entity_id=e.id, attribute="queue.count", value=e.queue.count,
                    unit=e.queue.unit_of_work, kind=ResultKind.OBSERVED) for e in queues]
    expl = Explanation(formula_id="TOTAL_QUEUED_ITEMS", formula="Sum of queue counts",
                       inputs=inputs, assumptions=["All queues use the same unit of work"])
    units = {e.queue.unit_of_work for e in queues}
    if len(units) > 1:
        return MetricResult(**base, state=ResultState.NOT_COMPUTABLE,
                            reason="queues are counted in different units of work",
                            entity_ids=[e.id for e in queues], explanation=expl)
    v = float(sum(e.queue.count for e in queues))
    unit = next(iter(units)) if units else None
    return MetricResult(**base, state=ResultState.VALUE, value=v, unit=unit,
                        display=show_count(v, unit), explanation=expl)


def _activity_values(ctx: _Context) -> list[ActivityValues]:
    out = []
    for a in ctx.model.activities():
        kids = ctx.model.children_of(a.id)
        rolled = a.metric_origin is MetricOrigin.ROLLED_UP and bool(kids)
        leaf = ctx.leaves[a.id]
        lt_unit = a.lead_time.unit if a.lead_time and not rolled else _common_unit(
            kids, "lead_time", TimeUnit.DAY)
        pt_unit = a.process_time.unit if a.process_time and not rolled else _common_unit(
            kids, "process_time", TimeUnit.MINUTE)

        def shown(minutes: float | None, unit: TimeUnit) -> Shown | None:
            if minutes is None:
                return None
            v = from_minutes(minutes, unit, ctx.cal)
            return Shown(value=v, unit=unit.value, display=show_duration(v, unit.value))

        quality = None
        if leaf.quality is not None:
            quality = Shown(value=leaf.quality * 100, unit="%",
                            display=show_percent(leaf.quality * 100))
        out.append(ActivityValues(activity_id=a.id, rolled_up=rolled,
                                  lead_time=shown(leaf.lead, lt_unit),
                                  process_time=shown(leaf.work, pt_unit),
                                  percent_complete_accurate=quality))
    return out


def analyze(model: ModelGraph, scope: CharterScope | None = None) -> Analysis:
    """Analyse one model version. Deterministic: same input, same output."""
    ctx = _Context(model)
    level1 = model.activities_in_scope(None)
    red = reduce_scope(model, level1, ctx.leaves)
    if not level1:
        source: list[MetricResult] = []
        graph: list[MetricResult] = []
        structure = "empty"
    else:
        source, graph = _summary(ctx, level1, red)
        structure = "notComputable" if red.agg is None else ("serial" if red.serial else "graph")

    extension = [*graph]
    if level1:
        extension.append(_queued_items(model, level1))

    issues = [
        IssueResult(rule_id=i.rule_id, title=i.rule.title, severity=i.rule.severity.value,
                    tag=i.rule.tag.value, citation=i.rule.citation, spec=i.rule.spec,
                    message=i.message, entity_ids=list(i.entity_ids))
        for i in run_checks(model, scope, ctx)
    ]
    return Analysis(
        engine_version=ENGINE_VERSION, calendar=model.calendar, structure=structure,
        rework_present=bool(red.rework_edge_ids), source_metrics=source,
        extension_metrics=extension,
        activity_metrics=([*_time_composition(ctx, level1, red),
                           *_utilization(ctx, level1, scope)] if level1 else []),
        activity_values=_activity_values(ctx), issues=issues)
