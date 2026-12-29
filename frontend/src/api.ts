// API client. Every operation of the workspace goes through here.
// The data types are generated from the back end's schema.

import type {
  Activity,
  AnalysisView,
  CarrierBook,
  CharterScope,
  Edge,
  IssueView,
  MetricResult,
  ModelGraph,
  ValueStream,
  VersionBundle,
} from './generated/api'

export type {
  Activity,
  AnalysisView,
  CarrierBook,
  CharterScope,
  Edge,
  IssueView,
  MetricResult,
  ModelGraph,
  ValueStream,
}

export type GraphNode = NonNullable<ModelGraph['nodes']>[number]
export type NodeType = 'Customer' | 'ExternalParty' | 'Activity' | 'InformationSystem' | 'Annotation'
export type FlowType = 'WorkFlow' | 'MaterialFlow' | 'InformationFlow'

// --- view models produced by the server's projections module -----------------

export interface QueueView {
  count: number | null
  unit_of_work: string | null
  count_display: string | null
  wait_display: string | null
  note: string | null
}

export interface FlowView {
  id: string
  type: FlowType
  source: string
  target: string
  share: number | null
  is_rework: boolean
  medium: 'Manual' | 'Electronic' | null
  queue: QueueView | null
  note: string | null
}

export interface BlockView {
  id: string
  name: string
  number: number
  column: number
  row: number
  function: string | null
  resource_count: number | null
  lead_time: string | null
  process_time: string | null
  percent_complete_accurate: string | null
  rolled_up: boolean
  has_children: boolean
  split_mode: string | null
  join_mode: string | null
  location: string | null
  unit_of_work: string | null
  non_process_time: string | null
  lead_time_share: string | null
  step_kind: StepKind
}

/** How a step is drawn: a process box, an inventory triangle, or a truck. */
export type StepKind = 'Work' | 'Stock' | 'Transport'

/** The map's timeline to scale, computed by the server. */
export interface TimeBarView {
  state: 'value' | 'incomplete' | 'notComputable' | 'empty'
  reason: string | null
  segments: {
    activity_id: string; name: string; step_kind: StepKind
    lead_time: string; process_time: string | null
    share: number; share_display: string; work_within: number | null
  }[]
  whole_map?: boolean
  alongside?: string[]
  total?: string
  /** Why this total differs from the end-to-end lead time, when it does. */
  versus_end_to_end?: string | null
  work?: string | null
  waiting?: string | null
  work_share?: string | null
  /** In a comparison: this bar's length as a percentage of the longer of the two. */
  scale?: number | null
}

export interface TimeRow {
  activity_id: string; name: string; team: string | null; step_kind: StepKind
  lead_time: string | null; process_time: string | null; waiting: string | null
  /** Percentages of the whole time: where the step starts and how much it takes. */
  start: number; width: number
  /** Percentage of the step that is hands-on work; null when not recorded. */
  working: number | null
  share_display: string | null
  rank: number | null
  other_route: boolean
  weight: 'major' | 'notable' | 'minor' | 'missing'
  /** The step on the longest route with the most time that can change. */
  gain: boolean
  /** What the charter says that suggests this time has to stay. Asked, never assumed. */
  ask_fixed: string | null
  /** Time that has to stay, as a percentage of the step. */
  fixed: { share: number; whole: boolean; display: string; reason: string | null; inside: string[] } | null
}

/** Where the time goes, from whatever is known so far. */
export interface TimeStoryView {
  state: 'value' | 'unknown' | 'looped' | 'empty'
  rows: TimeRow[]
  total?: string | null
  at_least?: boolean
  missing?: number
  biggest?: { activity_id: string; name: string; lead_time: string; share_display: string } | null
  fixed?: string | null
  unsettled?: string | null
  /** Work that adds value: not offered as time to cut. */
  value?: string | null
  open?: string | null
  gain?: { activity_id: string; name: string; open: string } | null
  top_three_share?: string | null
  working?: string | null
  waiting?: string | null
  versus_end_to_end?: string | null
  calendar_note?: string | null
}

export interface StepBrief { id: string; name: string; step_kind: StepKind; lead_time: string | null; process_time: string | null; what?: string }

/** A map beside the one it improves. Computed by the server. */
export interface Comparison {
  state: 'value' | 'none' | 'missing'
  reason: string | null
  headline?: string | null
  before_name?: string
  after_name?: string
  before_version_id?: string
  rows?: { id: string; label: string; before: string | null; after: string | null; change: string | null; verdict: 'better' | 'worse' | 'same' | null }[]
  removed?: StepBrief[]
  added?: StepBrief[]
  changed?: StepBrief[]
  unchanged?: number
  before_bar?: TimeBarView
  after_bar?: TimeBarView
  /** Both totals in round numbers, for a slide. */
  said?: (string | null)[]
  said_change?: string | null
  /** Steps the plan makes shorter than the time marked today as having to stay. */
  doubts?: string[]
  notes?: string[]
}

export interface SummaryItem {
  id: string
  label: string
  state: 'value' | 'incomplete' | 'notComputable'
  display: string | null
  reason: string | null
  tag: string
  graph_derived: boolean
}

export interface ConventionalMap {
  title_block: {
    organization: string | null
    value_stream_name: string | null
    demand_rate: string | null
    champion: string | null
    mapping_date: string | null
  }
  columns: number
  rows: number
  customers: { id: string; name: string }[]
  external_parties: { id: string; name: string }[]
  information_systems: { id: string; name: string }[]
  blocks: BlockView[]
  flows: FlowView[]
  annotations: { id: string; name: string; kind: string; targets: string[] }[]
  timeline: { activity_id: string; row: number; lead_time: string | null; process_time: string | null }[]
  summary: SummaryItem[]
  time_bar: TimeBarView
  time_story: TimeStoryView
}

export interface TopologyNode {
  id: string
  type: NodeType
  name: string
  parent: string | null
  level?: number
  function?: string | null
  lead_time?: string | null
  process_time?: string | null
  percent_complete_accurate?: string | null
  has_children?: boolean
  rolled_up?: boolean
  kind?: string
  step_kind?: StepKind
}

export interface Topology {
  nodes: TopologyNode[]
  edges: FlowView[]
}

export interface Target {
  category: string
  title: string
  evidence: string
  entity_ids: string[]
  magnitude: number
  caution: string | null
  basis: string
  tag: string
  category_title?: string
  model_id?: string
  stream?: string
  version_id?: string
}

/** The steps inside one activity over time, for one item and for several in a row. */
export interface InsideView {
  activity_id: string; name: string; unit: string; missing: number
  one: string | null; reason: string | null; in_listed_order: boolean
  steps: { activity_id: string; name: string; team: string | null; time: string | null; fixed: number; fixed_reason: string | null; has_fixed: boolean }[]
  runs: { items: number; total: string; bars: { activity_id: string; item: number; start: number; width: number }[] }[]
  pace: { activity_id: string; name: string; every: string } | null
  gap: { time: string; of: string; share_display: string } | null
}

export interface InsightsView {
  total: string | null
  at_least: boolean
  levers: { activity_id: string; name: string; open: string; saves: string; share_display: string; after: string; width: number; limited: boolean }[]
  /** The charter may protect these; they are not offered as levers until someone answers. */
  to_settle: { activity_id: string; name: string; time: string; says: string }[]
  no_effect?: { activity_id: string; name: string }[]
  together: { count: number; after: string; saves: string; share_display: string } | null
  groups: { title: 'By team' | 'By place'; rows: { name: string; time: string; share_display: string; width: number; fixed: number; fixed_display: string | null }[] }[]
  /** Items take different routes, so savings are averages over them. */
  average: boolean
  waits: { edge_id: string; from: string; to: string; time: string; width: number; stays: boolean }[]
  capacity: { activity_id: string; name: string; display: string; width: number; state: 'over' | 'near' | 'room' }[]
  evidence: { source: string; name: string; share_display: string; width: number }[]
  inside: InsideView[]
}

export interface SlideStep { activity_id: string; name: string; kind: StepKind; time: string }

/** The map as a short talk: round numbers in words, and proportions ready to draw. */
export type PresentationView = { state: 'empty' | 'looped' | 'unknown' } | {
  state: 'value'
  total: string
  at_least: boolean
  missing: string[]
  from: string | null
  to: string | null
  stops: (Omit<SlideStep, 'time'> & { time: string | null; steps: string[]; start: number; share: number })[]
  beside: string[]
  biggest: SlideStep & { count: number; whole_stays: boolean }
  squares: { activity_id: string | null; name: string; kind: StepKind | null; time: string; count: number }[]
  hands: { work: string; rest: string; side: number; none: boolean } | null
  other_route: OtherRoute | null
  stays: { parts: TimePart[]; steps: (SlideStep & { reason: string | null })[]; asks: string[] } | null
  what_if: {
    options: (SlideStep & { saves: string; open: string })[]
    results: Record<string, { after: string; saves: string | null; width: number; limited: boolean }>
    before: string; average: boolean
  } | null
  settle: SlideStep | null
  guessed: number
}

/** The longest of the routes that not every item takes, beside the longest of all. */
export interface OtherRoute { names: string[]; share: string; total: string; open: string; more: number }
export interface TimePart { kind: 'stays' | 'asks' | 'value' | 'open'; time: string; share: number }

export interface OverviewStep {
  activity_id: string; name: string; kind: StepKind; time: string | null; size: number; column: number; row: number
  state: 'stays' | 'part' | 'asks' | 'open'; stays: string | null; why: string | null; main: boolean; best: boolean; inside: number
  /** Time that adds value for the customer. */
  adds: string | null
}
export interface ValueView {
  steps: { activity_id: string; name: string; start: number; width: number; value_width: number; adds: string | null; so_far: string | null; level: number }[]
  asks: { activity_id: string; name: string }[]
  unknown: string[]; partly: string[]; complete: boolean; none: boolean; judged: boolean
  total: string; whole: string; share_display: string | null
}
export interface OverviewLevel {
  steps: OverviewStep[]; links: [string, string][]; columns: number; looped: boolean
  missing: number; total: string | null; gap: string | null; whole: string | null
}
/** The whole map as one picture. The top level has the empty key; the others are named by the step they are in. */
export interface OverviewView {
  levels: Record<string, OverviewLevel>
  value: ValueView | null
  from: string | null; to: string | null; total: string | null; at_least: boolean
  parts: TimePart[]; best: (SlideStep & { saves: string }) | null
  average: boolean
  other_route?: OtherRoute | null
  /** Answered "all of it" for a rule that does not say how long: worth a second look. */
  check: { activity_id: string; name: string; time: string; minutes: number; reason: string; note: string | null }[]
}
export interface StartPoint { activity_id: string; name: string; says: string; over?: boolean; bars?: { label: string; amount: string; width: number }[]; stream?: string; version_id?: string; unsure?: string | null }
/** Where to start: what limits the volume, and what would make it faster. */
export interface StartView { volume: StartPoint | null; time: StartPoint | null; unsure: string | null }

export type Talk = Extract<PresentationView, { state: 'value' }>

export type Bundle = Omit<VersionBundle, 'views' | 'targets'> & {
  targets: Target[]
  views: { conventional_map: ConventionalMap; topology: Topology; insights: InsightsView; presentation: PresentationView; overview: OverviewView; start: StartView }
}

export type LinkKind = 'Triggers' | 'Supplies' | 'Supports' | 'SegmentOf'

export interface CompanyStream {
  /** The plain name, and the time from start to finish in round numbers. */
  title: string
  total: string | null
  at_least: boolean
  model_id: string
  /** Set on an improved version: the map it is a plan for. */
  improves_model_id: string | null
  name: string
  kind: 'CustomerFacing' | 'ValueEnabling'
  request: string
  deliverable: string
  customer: string
  champion: string | null
  version_id: string
  version_number: number
  status: string
  demand_rate: string | null
  activities: number
  structure: string
  headline: { id: string; label: string; state: string; display: string | null; reason: string | null }[]
  open_issues: number
  errors: number
  targets: number
  boundaries: string[]
}

export type DependencyKind = 'Function' | 'Site' | 'System' | 'ExternalParty' | 'Customer'
export interface Dependency {
  kind: DependencyKind
  /** A team can also be someone's customer: every way this party appears. */
  kinds: DependencyKind[]
  name: string
  roles: string[]
  stream_count: number
  activity_count: number
  streams: { model_id: string; name: string; version_id: string; kinds: DependencyKind[]; roles: string[]; activities: { id: string; name: string; level: number }[] }[]
}

export interface AssistantClient {
  id: string
  name: string
  installed: boolean
  connected: boolean
  can_edit: boolean | null
  detail: string
  after_connecting: string
}

export interface AssistantList {
  available: boolean
  reason: string | null
  server_name: string
  manual: Record<string, unknown>
  clients: AssistantClient[]
}

export interface CompanyView {
  organization: string | null
  start: Omit<StartView, 'unsure'>
  streams: CompanyStream[]
  links: { id: string; from_model_id: string; to_model_id: string; kind: LinkKind; description: string }[]
  dependencies: Dependency[]
  target_categories: { id: string; title: string }[]
  targets: Target[]
  note: string
  /** Every company that has maps; an empty name means maps not filed under one. */
  companies: { name: string; maps: number }[]
}

/** What someone wrote with the Feedback button. It stays on this computer. */
export type FeedbackKind = 'confusing' | 'broken' | 'idea' | 'good'
export interface FeedbackItem { id: string; at: string; kind: FeedbackKind; page: string; text: string }

/** A map that was put away, with the improved versions that went with it. */
export interface ArchivedMap { model_id: string; name: string; organization: string | null; version_id: string; archived_at: string; with_it: string[] }

export interface ModelSummary {
  id: string
  name: string
  organization: string | null
  /** Set when this map is the improved version of another one. */
  improves: { name: string; model_id: string | null; version_id: string | null } | null
  value_stream: ValueStream
  latest_version_id: string
  latest_number: number
  latest_status: string
}

export type Operation =
  | { op: 'add_node'; node: Record<string, unknown> }
  | { op: 'update_node'; id: string; changes: Record<string, unknown> }
  | { op: 'remove_node'; id: string }
  | { op: 'add_edge'; edge: Record<string, unknown> }
  | { op: 'update_edge'; id: string; changes: Record<string, unknown> }
  | { op: 'remove_edge'; id: string }
  | { op: 'set_header'; [key: string]: unknown }
  | { op: 'set_scope'; scope: CharterScope | null }
  | { op: 'replace_graph'; graph: ModelGraph; scope: CharterScope | null; expected: string }

export interface ViewState {
  positions?: Record<string, Record<string, { x: number; y: number }>>
  collapsed?: string[]
}

export class ApiError extends Error {
  status: number
  problems: string[]

  constructor(status: number, problems: string[]) {
    super(problems.join('; ') || `Request failed (${status})`)
    this.status = status
    this.problems = problems
  }
}

// The key of this run of the program. Local storage is kept apart for every port, unlike cookies,
// so another program on this computer never gets it (docs/Security.md).
const KEY = 'vsm.key'

/** Trades the code in the address, which works once, for the key. False: this page stays closed. */
export async function unlock(): Promise<boolean> {
  const code = window.location.hash.match(/^#code=(.+)$/)?.[1]
  if (code) {
    window.history.replaceState(null, '', '/')
    try { window.localStorage.setItem(KEY, (await call<{ key: string }>('POST', '/session', { code })).key) } catch { /* used before: an earlier key may still work */ }
  }
  try { await call<void>('GET', '/session'); return true } catch (e) { return !(e instanceof ApiError && e.status === 401) }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), 'X-VSM-Key': window.localStorage.getItem(KEY) ?? '' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let problems: string[] = []
    try {
      const detail = (await response.json()).detail
      if (Array.isArray(detail?.problems)) problems = detail.problems
      else if (Array.isArray(detail))
        problems = detail.map((d: { loc?: unknown[]; msg?: string }) =>
          [d.loc?.slice(1).join('.'), d.msg].filter(Boolean).join(': '),
        )
      else if (typeof detail === 'string') problems = [detail]
    } catch {
      /* no body */
    }
    throw new ApiError(response.status, problems)
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T)
}

export interface Carriers { revision: number; book: CarrierBook }
export interface CarrierPick {
  route_id: string; route: string; currency: string; says: string; extra: string | null; rule: string
  order: { carrier_id: string; name: string; rate: string; state: 'first' | 'next' | 'unavailable'; extra: string | null; valid_until: string | null }[]
  aside: { carrier_id: string; name: string; reason: string; rate: string | null; ask: boolean }[]
  cautions: string[]
}

const org = (name: string) => `organization=${encodeURIComponent(name)}`

export const api = {
  carriers: (name: string) => call<Carriers>('GET', `/carriers?${org(name)}`),
  saveCarriers: (name: string, revision: number, book: CarrierBook) => call<Carriers>('PUT', `/carriers?${org(name)}`, { revision, book }),
  exampleCarriers: (name: string) => call<Carriers>('POST', `/carriers/example?${org(name)}`),
  pickCarrier: (name: string, route: string, unavailable: string[]) =>
    call<CarrierPick>('GET', `/carriers/pick?${[org(name), `route=${encodeURIComponent(route)}`, ...unavailable.map((id) => `unavailable=${encodeURIComponent(id)}`)].join('&')}`),
  listModels: () => call<ModelSummary[]>('GET', '/models'),
  createModel: (name: string, value_stream: ValueStream, organization?: string) =>
    call<{ model_id: string; version_id: string }>('POST', '/models', { name, value_stream, organization: organization || null, place_customer: true }),
  getModel: (id: string) =>
    call<{ id: string; name: string; value_stream: ValueStream | null; versions: { id: string; number: number; status: string }[] }>(
      'GET',
      `/models/${id}`,
    ),
  getVersion: (id: string) => call<Bundle>('GET', `/versions/${id}`),
  listFeedback: () => call<FeedbackItem[]>('GET', '/feedback'),
  addFeedback: (kind: FeedbackKind, page: string, text: string) => call<void>('POST', '/feedback', { kind, page, text }),
  removeFeedback: (id: string) => call<void>('DELETE', `/feedback/${id}`),
  listArchive: () => call<ArchivedMap[]>('GET', '/archive'),
  archive: (modelId: string) => call<{ maps: number }>('POST', `/models/${modelId}/archive`),
  restore: (modelId: string) => call<{ maps: number }>('POST', `/models/${modelId}/restore`),
  createImproved: (versionId: string) =>
    call<{ model_id: string; version_id: string }>('POST', `/versions/${versionId}/improved`),
  comparison: (versionId: string) => call<Comparison>('GET', `/versions/${versionId}/comparison`),
  /** `expected`: the fingerprint of the map the edits were made on; refused when it has changed since. */
  apply: (id: string, operations: Operation[], expected?: string) =>
    call<Bundle>('POST', `/versions/${id}/operations`, { operations, expected }),
  publish: (id: string) => call<Bundle>('POST', `/versions/${id}/publish`),
  newDraft: (id: string) => call<{ version_id: string }>('POST', `/versions/${id}/draft`),
  exportDocument: (id: string) => call<Record<string, unknown>>('GET', `/versions/${id}/export`),
  importDocument: (document: unknown) =>
    call<{ model_id: string; version_id: string }>('POST', '/import', document),
  company: (organization?: string) =>
    call<CompanyView>('GET', organization === undefined ? '/company' : `/company?organization=${encodeURIComponent(organization)}`),
  assistants: () => call<AssistantList>('GET', '/assistants'),
  connectAssistant: (id: string, allow_edits: boolean) =>
    call<AssistantClient>('POST', `/assistants/${id}/connect`, { allow_edits }),
  disconnectAssistant: (id: string) => call<AssistantClient>('POST', `/assistants/${id}/disconnect`),
  addLink: (from_model_id: string, to_model_id: string, kind: LinkKind, description: string) =>
    call<{ id: string }>('POST', '/company/links', { from_model_id, to_model_id, kind, description }),
  removeLink: (id: string) => call<void>('DELETE', `/company/links/${id}`),
  setValueStream: (modelId: string, vs: ValueStream) => call<void>('PUT', `/models/${modelId}/value-stream`, vs),
  exportCompany: (organization?: string) =>
    call<Record<string, unknown>>('GET', organization === undefined ? '/company/export' : `/company/export?organization=${encodeURIComponent(organization)}`),
  importCompany: (document: unknown) =>
    call<{ model_ids: Record<string, string>; notes: string[] }>('POST', '/company/import', document),
  getViewState: (modelId: string) => call<ViewState>('GET', `/models/${modelId}/view-state/workspace`),
  putViewState: (modelId: string, state: ViewState) =>
    call<void>('PUT', `/models/${modelId}/view-state/workspace`, state),
  acknowledge: (modelId: string, rule_id: string, entity_ids: string[], reason: string) =>
    call<void>('POST', `/models/${modelId}/acknowledgements`, { rule_id, entity_ids, reason }),
}

export function newId(prefix: string): string {
  return `${prefix}-${Math.random().toString(36).slice(2, 8)}`
}

/** A bundled example, with the plain-language description from its about.json. */
