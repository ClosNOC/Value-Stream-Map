// The company picture: suppliers, streams and customers from left to right, and how they connect.
// Cards are stacked by their real height, and the arrows find their way as they do on a map.

import {
  Background, BaseEdge, Controls, EdgeLabelRenderer, Handle, Position, ReactFlow, ReactFlowProvider, useNodesInitialized,
  useNodesState, useReactFlow, type Edge as FlowEdge, type EdgeProps, type Node as FlowNode, type NodeProps,
} from '@xyflow/react'
import { useEffect, useMemo } from 'react'

import type { CompanyStream, CompanyView, LinkKind } from './api'
import { layers } from './layout'
import { arrowOf, pathOf, routeAll, type Line, type Route } from './route'

type ChainData = { stream?: CompanyStream; name: string; role?: string; kind: string; column: number; band: number }
type ChainNode = FlowNode<ChainData>

function StreamNode({ data }: NodeProps<ChainNode>) {
  const s = data.stream!
  return (
    <div className={`chain-stream ${s.kind === 'ValueEnabling' ? 'support' : ''}`} data-testid="chain-stream">
      <Handle type="target" position={Position.Left} />
      <Handle type="source" position={Position.Right} />
      <span className="node-kind">{s.kind === 'ValueEnabling' ? 'Support stream' : 'Customer-facing stream'}</span>
      <strong>{s.name}</strong>
      <span className="chain-flow">{s.request} → {s.deliverable}</span>
      <dl>
        <div><dt>Start to finish</dt><dd className={s.total ? '' : 'missing'}>{s.total ? `${s.at_least ? 'at least ' : ''}${s.total}` : 'no times yet'}</dd></div>
        <div><dt>Demand</dt><dd className={s.demand_rate ? '' : 'missing'}>{s.demand_rate ?? 'not recorded'}</dd></div>
        <div><dt>Activities</dt><dd>{s.activities}</dd></div>
        <div><dt>Places to look</dt><dd>{s.targets}</dd></div>
      </dl>
    </div>
  )
}

function PartyNode({ data }: NodeProps<ChainNode>) {
  return (
    <div className={`chain-party chain-${data.kind}`}>
      <Handle type="target" position={Position.Left} />
      <Handle type="source" position={Position.Right} />
      <span className="node-kind">{data.role}</span>
      {data.name}
    </div>
  )
}

function ChainLine(props: EdgeProps) {
  const { route, label, strong } = props.data as { route?: Route; label?: string; strong: boolean }
  if (!route) return null
  const arrow = strong ? arrowOf(route.points, 13, 5) : arrowOf(route.points, 10, 3.8)
  return (
    <>
      {route.over.length > 0 && <path className="line-halo" d={route.over.map(([a, b]) => `M${a.x},${a.y}L${b.x},${b.y}`).join('')} />}
      <BaseEdge id={props.id} path={pathOf(arrow.line)} style={props.style} />
      <path className="line-head" d={arrow.head} style={{ fill: props.style?.stroke }} />
      {label && route.label && (
        <EdgeLabelRenderer>
          <span className="chain-label" style={{ transform: `translate(${route.label.x}px, ${route.label.y}px)` }}>{label}</span>
        </EdgeLabelRenderer>
      )}
    </>
  )
}

const nodeTypes = { stream: StreamNode, party: PartyNode }
const edgeTypes = { chain: ChainLine }
const CARD = { w: 250, h: 210, partyW: 190, partyH: 54, gapX: 120, gapY: 34 }

function buildChain(c: CompanyView, labels: Record<LinkKind, string>): { nodes: ChainNode[]; edges: FlowEdge[] } {
  const ids = c.streams.map((s) => s.model_id)
  // Streams can feed each other in a loop (deliveries bring packaging back, which is
  // reused). For left-to-right placement, a link that would close a loop is skipped.
  const forward: { source: string; target: string }[] = []
  const reaches = (from: string, to: string, seen = new Set<string>()): boolean => {
    if (from === to) return true
    seen.add(from)
    return forward.some((e) => e.source === from && !seen.has(e.target) && reaches(e.target, to, seen))
  }
  for (const l of c.links) {
    if (!reaches(l.to_model_id, l.from_model_id)) forward.push({ source: l.from_model_id, target: l.to_model_id })
  }
  const columns = layers(ids, forward)
  const byId = new Map(c.streams.map((s) => [s.model_id, s]))
  const nodes: ChainNode[] = []
  const edges: FlowEdge[] = []
  const at = { x: 0, y: 0 }
  // Customer-facing streams in the upper band, support streams in the lower band.
  columns.forEach((col, i) => col.forEach((id) => {
    const stream = byId.get(id)!
    nodes.push({ id, type: 'stream', position: at, data: { stream, name: '', kind: 'stream', column: i + 1, band: stream.kind === 'ValueEnabling' ? 1 : 0 } })
  }))
  const line = (id: string, source: string, target: string, strong: boolean, label?: string, dashed = false): FlowEdge => ({
    id, source, target, type: 'chain', data: { strong, label },
    style: { stroke: strong ? 'var(--line-work)' : 'var(--line-info)', strokeWidth: strong ? 2 : 1.3, strokeDasharray: dashed ? '6 5' : undefined },
  })
  for (const l of c.links) edges.push(line(l.id, l.from_model_id, l.to_model_id, true, labels[l.kind], l.kind === 'Supports'))
  const party = (id: string, name: string, role: string, kind: string, column: number, band: number) =>
    nodes.push({ id, type: 'party', position: at, data: { name, role, kind, column, band } })
  for (const d of c.dependencies) {
    // One party can start a stream and receive from another, so each stream says which.
    const as = (test: (s: (typeof d.streams)[number]) => boolean) => d.streams.filter(test)
    const customer = as((s) => s.kinds.includes('Customer'))
    const supplier = as((s) => s.kinds.includes('ExternalParty') && s.roles.includes('supplies'))
    const other = as((s) => s.kinds.includes('ExternalParty') && !s.kinds.includes('Customer') && !s.roles.includes('supplies'))
    if (customer.length > 0) {
      party(`customer:${d.name}`, d.name, 'Customer', 'customer', columns.length + 1, 0)
      for (const s of customer) edges.push(line(`${s.model_id}:customer:${d.name}`, s.model_id, `customer:${d.name}`, false))
    }
    if (supplier.length > 0) {
      party(`party:${d.name}`, d.name, 'Upstream party', 'supplier', 0, 0)
      for (const s of supplier) edges.push(line(`party:${d.name}:${s.model_id}`, `party:${d.name}`, s.model_id, false))
    }
    if (other.length > 0) {
      party(`other:${d.name}`, d.name, 'Regulator or other party', 'other', -1, 2)
      for (const s of other) edges.push(line(`other:${d.name}:${s.model_id}`, s.model_id, `other:${d.name}`, false, undefined, true))
    }
  }
  return { nodes, edges }
}

/** Puts the cards in their columns, each under the one before it, by the heights they really have. */
function arrange(nodes: ChainNode[]): ChainNode[] {
  const x = (column: number) => (column === 0 ? 0 : CARD.partyW + CARD.gapX + (column - 1) * (CARD.w + CARD.gapX))
  const height = (n: ChainNode) => n.measured?.height ?? (n.type === 'stream' ? CARD.h : CARD.partyH)
  const place = new Map<string, { x: number; y: number }>()
  let top = 0
  for (const band of [0, 1]) {
    const filled = new Map<number, number>()
    for (const n of nodes) {
      if (n.data.band !== band) continue
      const y = filled.get(n.data.column) ?? top
      place.set(n.id, { x: x(n.data.column), y })
      filled.set(n.data.column, y + height(n) + CARD.gapY)
    }
    top = Math.max(top, ...[...filled].filter(([c]) => band === 1 || nodes.some((n) => n.type === 'stream' && n.data.column === c)).map(([, y]) => y))
  }
  nodes.filter((n) => n.data.band === 2).forEach((n, i) => place.set(n.id, { x: x(1) + i * (CARD.partyW + 14), y: top + 16 }))
  return nodes.map((n) => ({ ...n, position: place.get(n.id)! }))
}

function Inner({ company, labels, open }: { company: CompanyView; labels: Record<LinkKind, string>; open: (versionId: string) => void }) {
  const flow = useReactFlow()
  const built = useMemo(() => buildChain(company, labels), [company, labels])
  const [state, setState, onNodesChange] = useNodesState<ChainNode>(built.nodes)
  useEffect(() => setState(built.nodes), [built.nodes, setState])
  const nodes = useMemo(() => arrange(state), [state])
  const ready = useNodesInitialized()
  useEffect(() => { if (ready) flow.fitView({ padding: 0.06 }) }, [ready, flow, built])

  const edges = useMemo(() => {
    if (!nodes.every((n) => n.measured?.width)) return []
    const boxes = nodes.map((n) => ({ id: n.id, type: n.type!, ...n.position, w: n.measured!.width!, h: n.measured!.height!, within: [] }))
    const lines: Line[] = built.edges.map((e) => {
      const { strong, label } = e.data as { strong: boolean; label?: string }
      return { id: e.id, source: e.source, target: e.target, kind: strong ? `link:${label}` : 'party', main: true, label: label ? [label] : [], gap: 4 }
    })
    const routes = routeAll(boxes, lines)
    return built.edges.map((e) => ({ ...e, data: { ...e.data, route: routes.get(e.id) } }))
  }, [nodes, built.edges])

  return (
    <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} onNodesChange={onNodesChange}
      nodesConnectable={false} nodesDraggable={false} elementsSelectable={false} minZoom={0.2}
      onNodeClick={(_, n) => { if (n.data.stream) open(n.data.stream.version_id) }}>
      <Background gap={24} size={1.7} color="var(--paper-dot)" />
      <Controls showInteractive={false} />
    </ReactFlow>
  )
}

export function Chain(props: { company: CompanyView; labels: Record<LinkKind, string>; open: (versionId: string) => void }) {
  return <div className="chain" data-testid="chain"><ReactFlowProvider><Inner {...props} /></ReactFlowProvider></div>
}
