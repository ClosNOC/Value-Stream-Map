"""The operational model: a directed, attributed graph.

Specification: docs/FileFormat.md A ModelGraph is the content of
one model version. It holds no layout: positions and collapsed groups are view
state and live elsewhere.

Structural rules that the data cannot make sense without are enforced here and
raise an error. Guideline-derived rules are warnings and live in the rule
catalogue.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, PrivateAttr, model_validator

from vsm.domain.quantities import (
    Calendar,
    DemandRate,
    Duration,
    MeasuredDuration,
    MeasuredPercent,
    Provenance,
    Strict,
)


class NodeType(StrEnum):
    CUSTOMER = "Customer"
    EXTERNAL_PARTY = "ExternalParty"
    ACTIVITY = "Activity"
    INFORMATION_SYSTEM = "InformationSystem"
    ANNOTATION = "Annotation"


class EdgeType(StrEnum):
    WORK_FLOW = "WorkFlow"
    MATERIAL_FLOW = "MaterialFlow"
    INFORMATION_FLOW = "InformationFlow"
    CONTAINS = "Contains"


class SplitMode(StrEnum):
    ALL = "All"  # parallel: the item goes along every outgoing edge
    ONE_OF = "OneOf"  # branching: the item takes one edge, by share


class JoinMode(StrEnum):
    ALL = "All"  # waits for every incoming edge
    ANY = "Any"  # starts when work arrives on any incoming edge


class MetricOrigin(StrEnum):
    ENTERED = "Entered"
    ROLLED_UP = "RolledUpFromChildren"


class StepKind(StrEnum):
    """What kind of step an activity is, for drawing it the way it is drawn by hand (X).

    Work is a process box. Stock is material or work sitting and waiting (the inventory
    triangle). Transport is a move between places (the truck). The kind changes how the
    step is drawn; it does not change any calculation.
    """

    WORK = "Work"
    STOCK = "Stock"
    TRANSPORT = "Transport"


class RiskLevel(StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class Medium(StrEnum):
    MANUAL = "Manual"
    ELECTRONIC = "Electronic"


class _Node(Strict):
    id: str = Field(min_length=1)
    name: str = ""
    note: str | None = None


class Customer(_Node):
    type: Literal[NodeType.CUSTOMER] = NodeType.CUSTOMER


class ExternalParty(_Node):
    type: Literal[NodeType.EXTERNAL_PARTY] = NodeType.EXTERNAL_PARTY


class InformationSystem(_Node):
    type: Literal[NodeType.INFORMATION_SYSTEM] = NodeType.INFORMATION_SYSTEM


class Annotation(_Node):
    """A callout. Kind Improvement is the future-state burst of Figure 1.4."""

    type: Literal[NodeType.ANNOTATION] = NodeType.ANNOTATION
    kind: Literal["Improvement", "Note"] = "Note"
    targets: list[str] = Field(default_factory=list)


class FixedTime(Strict):
    """Time of a step that has to stay, such as a required inspection or a drying time (X)."""

    # Empty: all of the step's time. Zero: a person answered that none of it has to stay.
    time: Duration | None = None
    reason: str | None = None


class ValueTime(Strict):
    """The working time of a step that adds value for the customer, as a person judged it (X)."""

    # Empty: all of the step's hands-on time. Zero: a person answered that none of it does.
    time: Duration | None = None


class Activity(_Node):
    """A unit of work. At level 1 it is a process block of the value stream map."""

    type: Literal[NodeType.ACTIVITY] = NodeType.ACTIVITY
    level: int = Field(default=1, ge=1)
    sequence_number: int | None = None
    function_id: str | None = None
    performed_by: str | None = None  # id of an ExternalParty or Customer node
    lead_time: MeasuredDuration | None = None
    process_time: MeasuredDuration | None = None
    percent_complete_accurate: MeasuredPercent | None = None
    resource_count: int | None = Field(default=None, ge=0)  # tag P: meaning unconfirmed
    metric_origin: MetricOrigin = MetricOrigin.ENTERED
    split_mode: SplitMode | None = None
    join_mode: JoinMode | None = None
    unit_of_work: str | None = None
    location: str | None = None
    step_kind: StepKind = StepKind.WORK  # X: drawing only, see StepKind
    # How the activity is controlled and what can go wrong (X: company understanding).
    control: str | None = None
    risk: str | None = None
    risk_level: RiskLevel | None = None
    # Capacity stated directly as items per period (sample finding 3), for example an
    # inspection with a fixed number of slots.
    throughput_limit: DemandRate | None = None
    # Time that cannot be cut (X: MetricDictionary section 8.10).
    fixed_time: FixedTime | None = None
    # Time that adds value for the customer (X: MetricDictionary section 8.15).
    value_time: ValueTime | None = None


Node = Annotated[
    Customer | ExternalParty | InformationSystem | Annotation | Activity,
    Field(discriminator="type"),
]


class Queue(Strict):
    """Items waiting at a hand-off. Count and wait time are each optional (sample finding 1)."""

    count: float | None = Field(default=None, ge=0)
    unit_of_work: str | None = None
    wait_time: Duration | None = None
    observed_on: date | None = None
    note: str | None = None


class Edge(Strict):
    id: str = Field(min_length=1)
    type: EdgeType
    source: str
    target: str
    queue: Queue | None = None
    share: float | None = Field(default=None, ge=0, le=1)
    is_rework: bool = False
    medium: Medium | None = None
    note: str | None = None


class OrganizationalFunction(Strict):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    is_support_function: bool = False


class UnitConversion(Strict):
    from_unit: str = Field(min_length=1)
    to_unit: str = Field(min_length=1)
    factor: float | None = Field(default=None, gt=0)
    provenance: Provenance = Field(default_factory=Provenance)


class TitleBlock(Strict):
    organization: str | None = None
    value_stream_name: str | None = None
    demand_rate: DemandRate | None = None
    champion: str | None = None
    mapping_date: date | None = None


class ModelSettings(Strict):
    # The source's cue for a process-level map is 30 or more blocks [CH1 p.11].
    # The threshold itself is a project choice (X).
    block_count_warning_threshold: int = Field(default=30, ge=1)


class Improves(Strict):
    """Marks a map as the improved (future-state) design of another map (X).

    The current map is found by its id, or, when the id is unknown here (after an import),
    by its name among the maps of the same company.
    """

    model_id: str | None = None
    name: str = Field(min_length=1)


class ModelGraph(Strict):
    calendar: Calendar = Field(default_factory=Calendar)
    title_block: TitleBlock = Field(default_factory=TitleBlock)
    settings: ModelSettings = Field(default_factory=ModelSettings)
    functions: list[OrganizationalFunction] = Field(default_factory=list, max_length=500)
    unit_conversions: list[UnitConversion] = Field(default_factory=list, max_length=500)
    # Far more than a readable map holds; without a limit a file could stall the program.
    nodes: list[Node] = Field(default_factory=list, max_length=1000)
    edges: list[Edge] = Field(default_factory=list, max_length=3000)
    improves: Improves | None = None  # X: this map is the improved version of that one

    # Indexes built once after validation. A graph is not modified in place:
    # operations produce a new graph.
    _by_id: dict[str, Node] = PrivateAttr(default_factory=dict)
    _activities: list[Activity] = PrivateAttr(default_factory=list)
    _parent: dict[str, str] = PrivateAttr(default_factory=dict)
    _children: dict[str, list[Activity]] = PrivateAttr(default_factory=dict)

    # ---- lookups -------------------------------------------------------

    def node(self, node_id: str) -> Node | None:
        return self._by_id.get(node_id)

    def activities(self) -> list[Activity]:
        return self._activities

    def parent_of(self, node_id: str) -> str | None:
        return self._parent.get(node_id)

    def children_of(self, node_id: str) -> list[Activity]:
        return self._children.get(node_id, [])

    def activities_in_scope(self, parent_id: str | None) -> list[Activity]:
        """Level-1 activities when parent_id is None, else the children of that activity."""
        if parent_id is None:
            return [a for a in self.activities() if a.level == 1]
        return self.children_of(parent_id)

    # ---- structural invariants (hard) -----------------------------------

    @model_validator(mode="after")
    def _structure(self) -> ModelGraph:
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("node ids must be unique")
        edge_ids = [e.id for e in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("edge ids must be unique")
        fn_ids = {f.id for f in self.functions}
        if len(fn_ids) != len(self.functions):
            raise ValueError("function ids must be unique")
        by_id = {n.id: n for n in self.nodes}
        self._by_id = by_id
        self._activities = [n for n in self.nodes if isinstance(n, Activity)]

        for a in self.activities():
            if a.function_id is not None and a.function_id not in fn_ids:
                raise ValueError(f"activity {a.id!r} refers to unknown function {a.function_id!r}")
            if a.performed_by is not None:
                p = by_id.get(a.performed_by)
                if not isinstance(p, ExternalParty | Customer):
                    raise ValueError(
                        f"activity {a.id!r}: performed_by must name an external party or customer"
                    )

        for n in self.nodes:
            if isinstance(n, Annotation):
                missing = [t for t in n.targets if t not in by_id and t not in edge_ids]
                if missing:
                    raise ValueError(f"annotation {n.id!r} targets unknown elements {missing}")

        parents: dict[str, str] = {}
        for e in self.edges:
            # G1: an edge connects two nodes of this model version.
            if e.source not in by_id or e.target not in by_id:
                raise ValueError(f"edge {e.id!r} refers to a node that does not exist")
            if e.source == e.target:
                raise ValueError(f"edge {e.id!r} connects a node to itself")
            s, t = by_id[e.source], by_id[e.target]
            if e.type is EdgeType.CONTAINS:
                if not (isinstance(s, Activity) and isinstance(t, Activity)):
                    raise ValueError(f"edge {e.id!r}: Contains connects two activities")
                if t.level != s.level + 1:
                    raise ValueError(f"edge {e.id!r}: a child is exactly one level below its parent")
                # G7: containment is a tree.
                if t.id in parents:
                    raise ValueError(f"activity {t.id!r} has more than one parent")
                parents[t.id] = s.id
            else:
                # G1: flow edges stay within one level.
                if isinstance(s, Activity) and isinstance(t, Activity) and s.level != t.level:
                    raise ValueError(f"edge {e.id!r}: a flow connects activities at the same level")
                if e.queue is not None and e.type is EdgeType.INFORMATION_FLOW:
                    raise ValueError(f"edge {e.id!r}: a queue sits on a work or material flow")
            if e.share is not None and e.type is not EdgeType.WORK_FLOW:
                raise ValueError(f"edge {e.id!r}: a branch share applies to a work flow")
            if e.is_rework and e.type is not EdgeType.WORK_FLOW:
                raise ValueError(f"edge {e.id!r}: rework applies to a work flow")

        for a in self.activities():
            if a.level > 1 and a.id not in parents:
                raise ValueError(f"activity {a.id!r} is below level 1 and has no parent")

        self._parent = parents
        children: dict[str, list[Activity]] = {}
        for a in self._activities:  # node order, so children keep their order
            if a.id in parents:
                children.setdefault(parents[a.id], []).append(a)
        self._children = children
        return self
