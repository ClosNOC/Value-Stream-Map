// Turns the server's projections into canvas nodes and edges.
//
// Only presentation arithmetic lives here (positions and sizes). No metric is
// calculated in the browser: every number shown is a display string that came
// from the server.

import type { Edge as FlowEdge, Node as FlowNode } from '@xyflow/react'

import type { Bundle, FlowView, GraphNode, IssueView, ViewState } from './api'
import type { Box as RouteBox, Line } from './route'

export type Mode = 'map' | 'topology'

export const SIZE = { actW: 180, actH: 132, colGap: 120, rowGap: 40, pad: 28, header: 34, drawnW: 124, drawnGap: 64 }
const X0 = 240
const WORK_Y = 250

export interface NodeData extends Record<string, unknown> {
  kind: string
  name: string
  number?: number
  fn?: string | null
  resourceCount?: number | null
  leadTime?: string | null
  processTime?: string | null
  quality?: string | null
  rolledUp?: boolean
  childCount?: number
  collapsed?: boolean
  issues?: number
  errors?: number
  splitMode?: string | null
  joinMode?: string | null
  annotationKind?: string
  stepKind?: string
  /** How large a part of the whole time this step is, as the server ranks it. */
  weight?: string
  share?: number
  longest?: boolean
  /** All of its time has to stay. */
  fixed?: boolean
  lines?: { label: string; value: string | null; reason?: string | null; tag?: string }[]
  title?: Bundle['views']['conventional_map']['title_block']
}

export function positionKey(mode: Mode, scope: string | null): string {
  return mode === 'map' ? `map:${scope ?? 'root'}` : 'topology'
}

/** Longest-path layering of a small directed graph. Falls back to input order on a cycle. */
export function layers(ids: string[], edges: { source: string; target: string }[]): string[][] {
  const inside = new Set(ids)
  const preds = new Map<string, string[]>(ids.map((id) => [id, []]))
  for (const e of edges) {
    if (inside.has(e.source) && inside.has(e.target)) preds.get(e.target)!.push(e.source)
  }
  const depth = new Map<string, number>()
  const visiting = new Set<string>()
  let cyclic = false
  const visit = (id: string): number => {
    if (depth.has(id)) return depth.get(id)!
    if (visiting.has(id)) {
      cyclic = true
      return 0
    }
    visiting.add(id)
    let d = 0
    for (const p of preds.get(id)!) d = Math.max(d, visit(p) + 1)
    visiting.delete(id)
    depth.set(id, d)
    return d
  }
  ids.forEach(visit)
  if (cyclic) return ids.map((id) => [id])
  const out: string[][] = []
  for (const id of ids) (out[depth.get(id)!] ??= []).push(id)
  return out.filter(Boolean)
}

function issueCounts(issues: IssueView[]): Map<string, { all: number; errors: number }> {
  const counts = new Map<string, { all: number; errors: number }>()
  for (const issue of issues) {
    if (issue.acknowledgement) continue
    for (const id of issue.entity_ids ?? []) {
      const c = counts.get(id) ?? { all: 0, errors: 0 }
      c.all += 1
      if (issue.severity === 'error') c.errors += 1
      counts.set(id, c)
    }
  }
  return counts
}

function handlesFor(source: string, target: string, type: string, kinds: Map<string, string>) {
  const s = kinds.get(source)
  const t = kinds.get(target)
  if (s === 'Activity' && t === 'Activity') {
    return type === 'InformationFlow'
      ? { sourceHandle: 'top', targetHandle: 'top' }
      : { sourceHandle: 'right', targetHandle: 'left' }
  }
  if (s === 'Customer') return { sourceHandle: 'left', targetHandle: 'top' }
  if (t === 'Customer') return { sourceHandle: 'top', targetHandle: 'right' }
  if (s === 'ExternalParty') return { sourceHandle: 'right', targetHandle: 'left' }
  if (t === 'ExternalParty') return { sourceHandle: 'left', targetHandle: 'right' }
  if (s === 'InformationSystem') return { sourceHandle: 'bottom', targetHandle: 'top' }
  if (t === 'InformationSystem') return { sourceHandle: 'top', targetHandle: 'bottom' }
  return { sourceHandle: 'right', targetHandle: 'left' }
}

function flowEdge(f: FlowView, kinds: Map<string, string>, selected: string | null, insertable = false): FlowEdge {
  const info = f.type === 'InformationFlow'
  const color = info ? (f.medium === 'Electronic' ? 'var(--line-electronic)' : 'var(--line-info)') : 'var(--line-work)'
  const labelParts: string[] = []
  if (f.queue?.count_display) labelParts.push(f.queue.count_display)
  if (f.queue?.wait_display) labelParts.push(`wait ${f.queue.wait_display}`)
  if (f.share !== null && f.share !== undefined) labelParts.push(`${Math.round(f.share * 100)}%`)
  if (f.is_rework) labelParts.push('rework')
  return {
    id: f.id,
    source: f.source,
    target: f.target,
    ...handlesFor(f.source, f.target, f.type, kinds),
    type: 'flow',
    selected: selected === f.id,
    data: {
      flowType: f.type,
      kind: info ? `${f.type}:${f.medium ?? ''}` : 'work',
      main: !info && !f.is_rework && kinds.get(f.source) === 'Activity' && kinds.get(f.target) === 'Activity',
      parts: labelParts,
      canInsert: insertable && !info && !f.is_rework && kinds.get(f.source) === 'Activity' && kinds.get(f.target) === 'Activity',
    },
    style: {
      stroke: color,
      strokeWidth: info ? 1.5 : 2.25,
      strokeDasharray: info && f.medium === 'Electronic' ? '5 4' : undefined,
    },
    className: `flow flow-${f.type}`,
  }
}

/** The boxes as they stand on the canvas, for finding the arrows a way between them. */
export function boxesOf(nodes: FlowNode<NodeData>[]): RouteBox[] {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  return nodes.map((n) => {
    let { x, y } = n.position
    const within: string[] = []
    for (let p = n.parentId ? byId.get(n.parentId) : undefined; p; p = p.parentId ? byId.get(p.parentId) : undefined) {
      x += p.position.x; y += p.position.y
      within.push(p.id)
    }
    return {
      id: n.id, type: n.type ?? '', x, y, within,
      w: n.measured?.width ?? SIZE.actW, h: n.measured?.height ?? SIZE.actH,
      above: n.data.longest && n.data.stepKind === 'Work' ? 28 : 0,
    }
  })
}

export function linesOf(edges: FlowEdge[], editing: boolean): Line[] {
  return edges.map((e) => {
    const d = e.data as { kind: string; main: boolean; parts: string[]; canInsert: boolean }
    return { id: e.id, source: e.source, target: e.target, kind: d.kind, main: d.main, label: d.parts, gap: editing && d.canInsert ? 15 : 6 }
  })
}

export interface Built {
  nodes: FlowNode<NodeData>[]
  edges: FlowEdge[]
}

interface Ctx {
  bundle: Bundle
  saved: Record<string, { x: number; y: number }>
  counts: Map<string, { all: number; errors: number }>
  selected: string | null
  readOnly: boolean
}

function place(ctx: Ctx, id: string, fallback: { x: number; y: number }) {
  return ctx.saved[id] ?? fallback
}

function activityData(ctx: Ctx, id: string): NodeData {
  const t = ctx.bundle.views.topology.nodes.find((n) => n.id === id)!
  const block = ctx.bundle.views.conventional_map.blocks.find((b) => b.id === id)
  const graphNode = ctx.bundle.graph.nodes!.find((n) => n.id === id) as GraphNode & {
    resource_count?: number | null
    split_mode?: string | null
    join_mode?: string | null
  }
  const c = ctx.counts.get(id)
  const time = ctx.bundle.views.conventional_map.time_story.rows.find((r) => r.activity_id === id)
  return {
    kind: 'Activity',
    weight: time?.weight,
    share: time?.width,
    longest: time?.rank === 1,
    fixed: time?.fixed?.whole,
    name: t.name,
    stepKind: t.step_kind,
    number: block?.number,
    fn: t.function,
    resourceCount: graphNode.resource_count,
    leadTime: t.lead_time,
    processTime: t.process_time,
    quality: t.percent_complete_accurate,
    rolledUp: t.rolled_up,
    childCount: ctx.bundle.views.topology.nodes.filter((n) => n.parent === id).length,
    splitMode: graphNode.split_mode,
    joinMode: graphNode.join_mode,
    issues: c?.all ?? 0,
    errors: c?.errors ?? 0,
  }
}

function otherNode(ctx: Ctx, n: { id: string; type: string; name: string; kind?: string }, pos: { x: number; y: number }): FlowNode<NodeData> {
  const c = ctx.counts.get(n.id)
  return {
    id: n.id,
    type: n.type,
    position: place(ctx, n.id, pos),
    selected: ctx.selected === n.id,
    draggable: true,
    data: { kind: n.type, name: n.name, annotationKind: n.kind, issues: c?.all ?? 0, errors: c?.errors ?? 0 },
  }
}

/** The conventional value stream map: level 1 only, with timeline and summary box. */
function buildMap(ctx: Ctx): Built {
  const map = ctx.bundle.views.conventional_map
  const nodes: FlowNode<NodeData>[] = []
  const colW = SIZE.actW + SIZE.colGap
  // A column that holds only triangles and trucks is narrower than one with a process box,
  // and needs less room beside it, so a long chain of stock still fits on the screen.
  const drawn = (b: { step_kind: string }) => b.step_kind !== 'Work'
  const columnCount = Math.max(map.columns, 1)
  const narrow = Array.from({ length: columnCount }, (_, c) => {
    const inColumn = map.blocks.filter((b) => b.column === c)
    return inColumn.length > 0 && inColumn.every(drawn)
  })
  const colX: number[] = []
  let cursor = X0
  for (let c = 0; c < columnCount; c++) {
    colX.push(cursor)
    const gap = narrow[c] || narrow[c + 1] ? SIZE.drawnGap : SIZE.colGap
    cursor += (narrow[c] ? SIZE.drawnW : SIZE.actW) + gap
  }
  const span = cursor - X0
  const rowH = SIZE.actH + SIZE.rowGap + 20
  const rows = Math.max(map.rows, 1)
  // An external party sits beside the activity it deals with: to the left when that is the
  // first column, otherwise in a band under the activities.
  const columnOf = new Map(map.blocks.map((b) => [b.id, b.column]))
  const partyColumn = (id: string): number | null => {
    const cols = map.flows
      .filter((f) => f.source === id || f.target === id)
      .map((f) => columnOf.get(f.source === id ? f.target : f.source))
      .filter((c): c is number => c !== undefined)
    return cols.length ? Math.min(...cols) : null
  }
  const beside = map.external_parties.filter((p) => (partyColumn(p.id) ?? 0) === 0)
  const below = map.external_parties.filter((p) => (partyColumn(p.id) ?? 0) > 0)
  const partyY = WORK_Y + rows * rowH - 6
  let timelineY = partyY + (below.length ? 84 : 16)

  nodes.push({
    id: '__title', type: 'Title', position: { x: X0 - 230, y: 0 }, draggable: false, selectable: false,
    data: { kind: 'Title', name: '', title: map.title_block },
  })
  map.customers.forEach((c, i) =>
    nodes.push(otherNode(ctx, { ...c, type: 'Customer' }, { x: X0 + Math.max(span - colW, 0) / 2 + 50 + i * 220, y: 0 })),
  )
  map.information_systems.forEach((s, i) =>
    nodes.push(otherNode(ctx, { ...s, type: 'InformationSystem' }, {
      x: X0 + ((i + 0.5) * span) / map.information_systems.length - 80, y: 124,
    })),
  )
  beside.forEach((p, i) =>
    nodes.push(otherNode(ctx, { ...p, type: 'ExternalParty' }, { x: X0 - 230, y: WORK_Y + 30 + i * 84 })),
  )
  const taken = new Map<number, number>()
  below.forEach((p) => {
    const col = partyColumn(p.id)!
    const n = taken.get(col) ?? 0
    taken.set(col, n + 1)
    nodes.push(otherNode(ctx, { ...p, type: 'ExternalParty' }, { x: colX[col] + 20 + n * 150, y: partyY }))
  })
  const blockX = new Map<string, number>()
  for (const b of map.blocks) {
    // A triangle or truck in a wide column is centred under the boxes it shares it with.
    const inset = drawn(b) && !narrow[b.column] ? (SIZE.actW - SIZE.drawnW) / 2 : 0
    const pos = place(ctx, b.id, { x: colX[b.column] + inset, y: WORK_Y + b.row * rowH })
    blockX.set(b.id, pos.x)
    // Keep the timeline under the lowest block, wherever blocks have been dragged.
    timelineY = Math.max(timelineY, pos.y + SIZE.actH + 70)
    nodes.push({
      id: b.id, type: 'Activity', position: pos, selected: ctx.selected === b.id,
      data: activityData(ctx, b.id),
    })
  }
  map.annotations.forEach((a, i) => {
    const anchor = nodes.find((n) => n.id === a.targets[0])
    nodes.push(otherNode(ctx, { ...a, type: 'Annotation' }, anchor
      ? { x: anchor.position.x + 40, y: anchor.position.y - 62 }
      : { x: X0 + i * 150, y: WORK_Y - 70 }))
  })
  for (const t of map.timeline) {
    nodes.push({
      id: `__tl:${t.activity_id}`, type: 'Timeline', draggable: false, selectable: false,
      position: { x: blockX.get(t.activity_id)!, y: timelineY + t.row * 80 },
      data: { kind: 'Timeline', name: '', leadTime: t.lead_time, processTime: t.process_time, stepKind: map.blocks.find((b) => b.id === t.activity_id)?.step_kind },
    })
  }
  if (map.blocks.length > 0) {
    const right = Math.max(...map.blocks.map((b) => blockX.get(b.id)!)) + SIZE.actW + 36
    nodes.push({
      id: '__summary', type: 'Summary', draggable: false, selectable: false,
      position: { x: right, y: timelineY - 6 },
      data: { kind: 'Summary', name: '', lines: map.summary.map((s) => ({ label: s.label, value: s.display, reason: s.reason, tag: s.tag })) },
    })
  }
  const kinds = new Map(nodes.map((n) => [n.id, n.type!]))
  return { nodes, edges: map.flows.map((f) => flowEdge(f, kinds, ctx.selected, true)) }
}

interface Box { w: number; h: number; nodes: FlowNode<NodeData>[] }

/** Lays out the activities that share a parent; expanded parents contain their children. */
function layoutScope(ctx: Ctx, parent: string | null, collapsed: Set<string>, nested: boolean): Box {
  const topo = ctx.bundle.views.topology
  const members = topo.nodes.filter((n) => n.type === 'Activity' && n.parent === parent)
  const ids = members.map((n) => n.id)
  const columns = layers(ids, topo.edges.filter((e) => e.type === 'WorkFlow' && !e.is_rework))
  const inner = new Map<string, Box>()
  for (const id of ids) {
    const kids = topo.nodes.some((n) => n.parent === id)
    if (nested && kids && !collapsed.has(id)) inner.set(id, layoutScope(ctx, id, collapsed, nested))
  }
  const size = (id: string) => {
    const box = inner.get(id)
    return box ? { w: box.w + 2 * SIZE.pad, h: box.h + SIZE.pad + SIZE.header + 12 } : { w: SIZE.actW, h: SIZE.actH }
  }
  const out: FlowNode<NodeData>[] = []
  let x = 0
  let height = 0
  for (const column of columns) {
    let y = 0
    let width = 0
    for (const id of column) {
      const s = size(id)
      const box = inner.get(id)
      const pos = place(ctx, id, { x: x + (parent ? SIZE.pad : 0), y: y + (parent ? SIZE.header + 12 : 0) })
      out.push({
        id, type: box ? 'Group' : 'Activity', position: pos, selected: ctx.selected === id,
        ...(parent && nested ? { parentId: parent, extent: 'parent' as const } : {}),
        ...(box ? { style: { width: s.w, height: s.h } } : {}),
        data: { ...activityData(ctx, id), collapsed: collapsed.has(id) },
      })
      if (box) out.push(...box.nodes)
      y += s.h + SIZE.rowGap
      width = Math.max(width, s.w)
    }
    height = Math.max(height, y - SIZE.rowGap)
    x += width + SIZE.colGap
  }
  return { w: Math.max(x - SIZE.colGap, SIZE.actW), h: Math.max(height, SIZE.actH), nodes: out }
}

/** One level of the hierarchy on its own: the lower-level model of an activity. */
function buildChildScope(ctx: Ctx, scope: string): Built {
  const box = layoutScope(ctx, scope, new Set(), false)
  const nodes = box.nodes.map((n) => ({ ...n, position: ctx.saved[n.id] ?? { x: n.position.x + 120, y: n.position.y + 80 } }))
  const inside = new Set(nodes.map((n) => n.id))
  const kinds = new Map(nodes.map((n) => [n.id, 'Activity']))
  const edges = ctx.bundle.views.topology.edges
    .filter((e) => inside.has(e.source) && inside.has(e.target))
    .map((e) => flowEdge(e, kinds, ctx.selected, true))
  return { nodes, edges }
}

/** Every node and edge at every level, with collapsible groups. */
function buildTopology(ctx: Ctx, collapsed: Set<string>): Built {
  const topo = ctx.bundle.views.topology
  const box = layoutScope(ctx, null, collapsed, true)
  const shift = (n: FlowNode<NodeData>) =>
    n.parentId || ctx.saved[n.id] ? n : { ...n, position: { x: n.position.x + X0, y: n.position.y + WORK_Y - 60 } }
  const nodes: FlowNode<NodeData>[] = box.nodes.map(shift)
  const others = (type: string) => topo.nodes.filter((n) => n.type === type)
  others('Customer').forEach((n, i) => nodes.push(otherNode(ctx, n, { x: X0 + box.w / 2 - 70 + i * 220, y: 10 })))
  others('InformationSystem').forEach((n, i, all) =>
    nodes.push(otherNode(ctx, n, { x: X0 + ((i + 0.5) * box.w) / all.length - 60, y: 120 })))
  others('ExternalParty').forEach((n, i) => nodes.push(otherNode(ctx, n, { x: X0 - 250, y: WORK_Y - 60 + i * 96 })))
  others('Annotation').forEach((n, i) => nodes.push(otherNode(ctx, n, { x: X0 + i * 160, y: WORK_Y + box.h + 20 })))

  // An edge to a hidden child is drawn to its nearest visible ancestor.
  const parentOf = new Map(topo.nodes.map((n) => [n.id, n.parent]))
  const visible = new Set(nodes.map((n) => n.id))
  const resolve = (id: string): string | null => {
    let cur: string | null | undefined = id
    while (cur && !visible.has(cur)) cur = parentOf.get(cur)
    return cur ?? null
  }
  const kinds = new Map(nodes.map((n) => [n.id, n.type === 'Group' ? 'Activity' : n.type!]))
  const edges: FlowEdge[] = []
  for (const e of topo.edges) {
    const source = resolve(e.source)
    const target = resolve(e.target)
    if (!source || !target || source === target) continue
    edges.push(flowEdge({ ...e, source, target }, kinds, ctx.selected))
  }
  return { nodes, edges }
}

export function build(
  bundle: Bundle, mode: Mode, scope: string | null, viewState: ViewState, selected: string | null,
): Built {
  const ctx: Ctx = {
    bundle,
    saved: viewState.positions?.[positionKey(mode, scope)] ?? {},
    counts: issueCounts(bundle.analysis.issues),
    selected,
    readOnly: bundle.version.status !== 'draft',
  }
  if (mode === 'topology') return buildTopology(ctx, new Set(viewState.collapsed ?? []))
  return scope ? buildChildScope(ctx, scope) : buildMap(ctx)
}
