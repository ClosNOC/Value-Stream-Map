"""Inconsistency detection: one check per rule of the catalogue.

The catalogue itself (ids, tags, citations) is vsm.domain.rules. Each function
here evaluates one rule against a model and returns the issues it raises.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import networkx as nx

from vsm.analytics.reduction import work_graph
from vsm.domain.model import (
    Activity,
    Customer,
    EdgeType,
    ExternalParty,
    JoinMode,
    MetricOrigin,
    ModelGraph,
    SplitMode,
)
from vsm.domain.rules import RULES, Issue
from vsm.domain.valuestream import CharterScope

Check = Callable[[ModelGraph, CharterScope | None, Any], list[Issue]]
CHECKS: dict[str, Check] = {}


def check(rule_id: str) -> Callable[[Check], Check]:
    if rule_id not in RULES:
        raise KeyError(f"no rule {rule_id} in the catalogue")

    def register(fn: Check) -> Check:
        CHECKS[rule_id] = fn
        return fn

    return register


def _scopes(model: ModelGraph) -> list[tuple[str | None, list[Activity]]]:
    """Level 1, then the children of every activity that has any."""
    scopes: list[tuple[str | None, list[Activity]]] = [(None, model.activities_in_scope(None))]
    for a in model.activities():
        kids = model.children_of(a.id)
        if kids:
            scopes.append((a.id, kids))
    return scopes


def _label(a: Activity) -> str:
    return a.name or a.id


@check("M1")
def no_information_flow(model, scope, ctx) -> list[Issue]:
    if not model.activities_in_scope(None):
        return []
    if any(e.type is EdgeType.INFORMATION_FLOW for e in model.edges):
        return []
    return [Issue("M1", "The map shows no information flow. A value stream map has three "
                        "components: information flow, work flow and a timeline.")]


@check("M2")
def one_customer(model, scope, ctx) -> list[Issue]:
    if not model.activities_in_scope(None):
        return []
    customers = [n for n in model.nodes if isinstance(n, Customer)]
    if len(customers) == 1:
        return []
    found = "none" if not customers else str(len(customers))
    return [Issue("M2", f"The map must show exactly one customer; it shows {found}.",
                  tuple(c.id for c in customers))]


@check("M3")
def missing_metrics(model, scope, ctx) -> list[Issue]:
    out = []
    for a in model.activities_in_scope(None):
        if a.metric_origin is MetricOrigin.ROLLED_UP and model.children_of(a.id):
            continue
        missing = [name for name, v in (("lead time", a.lead_time),
                                        ("process time", a.process_time),
                                        ("%C&A", a.percent_complete_accurate)) if v is None]
        if missing:
            out.append(Issue("M3", f"'{_label(a)}' has no {', '.join(missing)}. A map without "
                                   "metrics gives no baseline to measure improvement from.",
                             (a.id,)))
    return out


@check("M4")
def too_many_blocks(model, scope, ctx) -> list[Issue]:
    blocks = model.activities_in_scope(None)
    limit = model.settings.block_count_warning_threshold
    if len(blocks) < limit:
        return []
    return [Issue("M4", f"The map has {len(blocks)} process blocks (warning threshold {limit}). "
                        "Maps with this many steps are usually process-level maps; consider "
                        "moving detail into lower levels.")]


@check("B1")
def process_time_exceeds_lead_time(model, scope, ctx) -> list[Issue]:
    out = []
    cal = model.calendar
    for a in model.activities():
        if a.lead_time and a.process_time and \
                a.process_time.minutes(cal) > a.lead_time.minutes(cal) + 1e-9:
            out.append(Issue("B1", f"'{_label(a)}': process time is greater than lead time "
                                   f"on a {cal.hours_per_day:g}-hour day.", (a.id,)))
    return out


@check("N1")
def more_fixed_than_taken(model, scope, ctx) -> list[Issue]:
    cal = model.calendar
    return [Issue("N1", f"'{_label(a)}': more time is marked as fixed than the step takes. "
                        "Only the step's own time is counted.", (a.id,))
            for a in model.activities()
            if a.fixed_time and a.fixed_time.time and a.lead_time
            and a.fixed_time.time.minutes(cal) > a.lead_time.minutes(cal) + 1e-9]


@check("N2")
def more_value_than_taken(model, scope, ctx) -> list[Issue]:
    cal = model.calendar
    return [Issue("N2", f"'{_label(a)}': more time is marked as adding value than the step takes. "
                        "Only the step's own time is counted.", (a.id,))
            for a in model.activities()
            if a.value_time and a.value_time.time and a.lead_time
            and a.value_time.time.minutes(cal) > a.lead_time.minutes(cal) + 1e-9]


def _same(a: str | None, b: str | None) -> bool:
    return (a or "").strip().casefold() == (b or "").strip().casefold()


@check("S1")
def fence_posts(model, scope, ctx) -> list[Issue]:
    if scope is None:
        return []
    level1 = model.activities_in_scope(None)
    if not level1:
        return []
    g, _ = work_graph(model, level1)
    by_id = {a.id: a for a in level1}
    out = []
    if scope.first_step:
        entries = [by_id[n] for n in g.nodes if g.in_degree(n) == 0]
        if not any(_same(a.name, scope.first_step) for a in entries):
            out.append(Issue("S1", f"The charter's first step is '{scope.first_step}', but the "
                                   "map starts with "
                                   f"{', '.join(repr(_label(a)) for a in entries)}. Moving a "
                                   "fence post needs a new charter version.",
                             tuple(a.id for a in entries)))
    if scope.last_step:
        exits = [by_id[n] for n in g.nodes if g.out_degree(n) == 0]
        if not any(_same(a.name, scope.last_step) for a in exits):
            out.append(Issue("S1", f"The charter's last step is '{scope.last_step}', but the map "
                                   f"ends with {', '.join(repr(_label(a)) for a in exits)}. "
                                   "Moving a fence post needs a new charter version.",
                             tuple(a.id for a in exits)))
    return out


_NOUN_ENDINGS = ("tion", "sion")
_NOUN_WORDS = {"entry", "check-in", "put-away", "processing", "handling", "review", "approval"}


def looks_like_verb_noun(name: str) -> bool:
    """A cautious test: flags single words and names that end in a nominalization."""
    words = name.replace(",", " ").split()
    if len(words) < 2:
        return False
    last = words[-1].casefold()
    return not (last.endswith(_NOUN_ENDINGS) or last in _NOUN_WORDS)


@check("S3")
def verb_noun_names(model, scope, ctx) -> list[Issue]:
    out = []
    for a in model.activities():
        if a.name and not looks_like_verb_noun(a.name):
            out.append(Issue("S3", f"'{a.name}' does not read as verb plus noun "
                                   "(for example 'enter order', not 'order entry').", (a.id,)))
    return out


@check("D1")
def demand_rate_agrees(model, scope, ctx) -> list[Issue]:
    shown = model.title_block.demand_rate
    if scope is None or scope.demand_rate is None or shown is None:
        return []
    c = scope.demand_rate
    if (shown.quantity, shown.unit_of_work.casefold(), shown.period) == \
            (c.quantity, c.unit_of_work.casefold(), c.period):
        return []
    return [Issue("D1", f"The title block shows {shown.quantity:g} {shown.unit_of_work} per "
                        f"{shown.period.value}; the charter states {c.quantity:g} "
                        f"{c.unit_of_work} per {c.period.value}.")]


@check("G4")
def on_a_path(model, scope, ctx) -> list[Issue]:
    level1 = model.activities_in_scope(None)
    customers = [n.id for n in model.nodes if isinstance(n, Customer)]
    if not level1 or not customers:
        return []
    origins = customers + [n.id for n in model.nodes if isinstance(n, ExternalParty)]
    g = nx.DiGraph()
    g.add_nodes_from(n.id for n in model.nodes)
    g.add_edges_from((e.source, e.target) for e in model.edges
                     if e.type is not EdgeType.CONTAINS)
    reach_customer = set().union(*(nx.ancestors(g, c) for c in customers))
    from_origin = set().union(*(nx.descendants(g, o) for o in origins))
    out = []
    for a in level1:
        problems = []
        if a.id not in from_origin:
            problems.append("no path leads to it from the customer or a supplier")
        if a.id not in reach_customer:
            problems.append("no path leads from it to the customer")
        if problems:
            out.append(Issue("G4", f"'{_label(a)}': {' and '.join(problems)}.", (a.id,)))
    return out


@check("G5")
def cycle_without_rework(model, scope, ctx) -> list[Issue]:
    out = []
    for _, acts in _scopes(model):
        g, _ = work_graph(model, acts)
        if not nx.is_directed_acyclic_graph(g):
            cycle = tuple(u for u, _ in nx.find_cycle(g))
            out.append(Issue("G5", "The work flow loops back on itself. A loop is allowed only "
                                   "through an edge marked as rework.", cycle))
    return out


def _outgoing_work(model: ModelGraph, a: Activity):
    return [e for e in model.edges
            if e.type is EdgeType.WORK_FLOW and e.source == a.id and not e.is_rework]


@check("G6")
def shares_sum_to_one(model, scope, ctx) -> list[Issue]:
    out = []
    for a in model.activities():
        if a.split_mode is not SplitMode.ONE_OF:
            continue
        outs = _outgoing_work(model, a)
        if len(outs) < 2:
            continue
        if any(e.share is None for e in outs):
            out.append(Issue("G6", f"'{_label(a)}' is a branching point, but not every outgoing "
                                   "flow has a share.", (a.id, *(e.id for e in outs))))
        elif abs(sum(e.share for e in outs) - 1.0) > 1e-6:
            out.append(Issue("G6", f"'{_label(a)}': branch shares sum to "
                                   f"{sum(e.share for e in outs):g}, not 1.",
                             (a.id, *(e.id for e in outs))))
    return out


@check("G8")
def child_entry_and_exit(model, scope, ctx) -> list[Issue]:
    out = []
    for parent_id, acts in _scopes(model):
        if parent_id is None:
            continue
        g, _ = work_graph(model, acts)
        if not any(g.in_degree(n) == 0 for n in g.nodes) or \
                not any(g.out_degree(n) == 0 for n in g.nodes):
            out.append(Issue("G8", "The lower-level model has no identifiable entry or exit "
                                   "activity.", (parent_id,)))
    return out


@check("G9")
def parallel_split_has_join(model, scope, ctx) -> list[Issue]:
    out = []
    for _, acts in _scopes(model):
        g, _ = work_graph(model, acts)
        by_id = {a.id: a for a in acts}
        for a in acts:
            succ = list(g.successors(a.id))
            if a.split_mode is not SplitMode.ALL or len(succ) < 2:
                continue
            common = set.intersection(*({s} | nx.descendants(g, s) for s in succ))
            if not any(by_id[n].join_mode is JoinMode.ALL for n in common):
                out.append(Issue("G9", f"'{_label(a)}' starts parallel work, but no later "
                                       "activity is marked as waiting for all branches.",
                                 (a.id,)))
    return out


@check("G10")
def units_of_work_convert(model, scope, ctx) -> list[Issue]:
    known = {(c.from_unit.casefold(), c.to_unit.casefold())
             for c in model.unit_conversions if c.factor is not None}
    by_id = {a.id: a for a in model.activities()}
    out = []
    for e in model.edges:
        if e.type is not EdgeType.WORK_FLOW:
            continue
        s, t = by_id.get(e.source), by_id.get(e.target)
        if not s or not t or not s.unit_of_work or not t.unit_of_work:
            continue
        u, v = s.unit_of_work.casefold(), t.unit_of_work.casefold()
        if u != v and (u, v) not in known and (v, u) not in known:
            out.append(Issue("G10", f"'{_label(s)}' works in {s.unit_of_work} and "
                                    f"'{_label(t)}' in {t.unit_of_work}, with no conversion "
                                    "between them.", (s.id, t.id, e.id)))
    return out


@check("G11")
def split_mode_set(model, scope, ctx) -> list[Issue]:
    out = []
    for a in model.activities():
        if a.split_mode is None and len(_outgoing_work(model, a)) > 1:
            out.append(Issue("G11", f"'{_label(a)}' has several outgoing work flows. State "
                                    "whether the work goes along all of them (parallel) or one "
                                    "of them (branching).", (a.id,)))
    return out


@check("H1")
def entered_agrees_with_rollup(model, scope, ctx) -> list[Issue]:
    out = []
    cal = model.calendar
    for a in model.activities():
        if a.metric_origin is not MetricOrigin.ENTERED:
            continue
        r = ctx.child_rollup(a)
        if r is None or r.agg is None:
            continue
        pairs = (
            ("lead time", a.lead_time.minutes(cal) if a.lead_time else None, r.agg.lead),
            ("process time", a.process_time.minutes(cal) if a.process_time else None, r.agg.work),
            ("%C&A", a.percent_complete_accurate.ratio if a.percent_complete_accurate else None,
             r.agg.quality),
        )
        differing = [name for name, entered, rolled in pairs
                     if entered is not None and rolled is not None
                     and abs(entered - rolled) > 0.005 * max(abs(entered), abs(rolled), 1e-9)]
        if differing:
            out.append(Issue("H1", f"'{_label(a)}': the entered {', '.join(differing)} "
                                   "differs from the roll-up of its lower-level model.",
                             (a.id,)))
    return out


def run_checks(model: ModelGraph, scope: CharterScope | None, ctx: Any) -> list[Issue]:
    issues: list[Issue] = []
    for rule_id in RULES:  # catalogue order
        issues.extend(CHECKS[rule_id](model, scope, ctx))
    return issues
