// Canvas node components. They display what the server computed and nothing else.

import { Handle, type NodeProps, type Node as FlowNode, Position } from '@xyflow/react'
import { createContext, useContext } from 'react'

import type { NodeData } from './layout'

type P = NodeProps<FlowNode<NodeData>>

export const CanvasActions = createContext<{
  toggleCollapsed: (id: string) => void
  open: (id: string) => void
  select: (id: string) => void
  /** Present only while the map is being edited. */
  insertOn?: (edgeId: string) => void
  nameOf: (id: string) => string
}>({ toggleCollapsed: () => {}, open: () => {}, select: () => {}, nameOf: (id) => id })

function Handles() {
  // Loose connection mode: any handle can start or end a flow.
  return (
    <>
      <Handle id="left" type="source" position={Position.Left} />
      <Handle id="right" type="source" position={Position.Right} />
      <Handle id="top" type="source" position={Position.Top} />
      <Handle id="bottom" type="source" position={Position.Bottom} />
    </>
  )
}

function Badge({ data }: { data: NodeData }) {
  if (!data.issues) return null
  const label = `${data.issues} ${data.issues === 1 ? 'issue' : 'issues'}`
  return (
    <span className={`badge ${data.errors ? 'badge-error' : 'badge-warning'}`} title={label} aria-label={label}>
      {data.issues}
    </span>
  )
}

/** The three figures of a step, in words. What is missing is named once, not three times. */
function Figures({ data }: { data: NodeData }) {
  const missing = [
    data.leadTime ? '' : 'lead time', data.processTime ? '' : 'process time', data.quality ? '' : 'quality',
  ].filter(Boolean)
  return (
    <div className="figures">
      {data.leadTime && (
        <p className="figure-main" title="Lead time (LT): from arriving to finished, waiting included">
          <strong>{data.leadTime}</strong> <span>lead time</span>
        </p>
      )}
      {(data.processTime || data.quality) && (
        <p className="figure-more">
          {data.processTime && <span title="Process time (PT)"><b>{data.processTime}</b> hands-on</span>}
          {data.quality && <span title="Percent complete and accurate (%C&A)"><b>{data.quality}</b> usable</span>}
        </p>
      )}
      {missing.length > 0 && <p className={data.leadTime ? 'figure-missing minor' : 'figure-missing'}>{missing.length === 3 ? 'No figures yet' : `No ${missing.join(' or ')} yet`}</p>}
    </div>
  )
}

/** How much of the whole time a step takes, drawn on the step itself. */
function TimeShare({ data }: { data: NodeData }) {
  if (!data.share) return null
  return (
    <>
      <span className="time-share" aria-hidden="true"><i style={{ width: `${data.share}%` }} /></span>
      {data.longest && <span className="longest">{data.fixed ? 'Longest, but has to stay' : 'Takes the longest'}</span>}
    </>
  )
}

/** Stock sitting and waiting: the inventory triangle of a drawn map, with how long it waits. */
function StockNode({ data, selected }: { data: NodeData; selected?: boolean }) {
  return (
    <div className={`node drawn stock time-${data.weight} ${selected ? 'selected' : ''}`} data-testid="activity-node" data-step-kind="Stock">
      <Handles />
      <svg viewBox="0 0 120 84" aria-hidden="true">
        <path d="M60 5 L114 79 H6 Z" />
      </svg>
      <span className={`drawn-time ${data.leadTime ? '' : 'missing'}`}>{data.leadTime ?? 'no time yet'}</span>
      <span className="drawn-name">{data.name || 'Unnamed stock'} <Badge data={data} /></span>
      <TimeShare data={data} />
    </div>
  )
}

/** A move between places: the truck of a drawn map, with how long the trip takes. */
function TransportNode({ data, selected }: { data: NodeData; selected?: boolean }) {
  return (
    <div className={`node drawn transport time-${data.weight} ${selected ? 'selected' : ''}`} data-testid="activity-node" data-step-kind="Transport">
      <Handles />
      <svg viewBox="0 0 120 64" aria-hidden="true">
        <path d="M6 12 H74 V48 H6 Z" />
        <path d="M74 24 H96 L112 38 V48 H74 Z" />
        <path d="M82 30 H94 L102 38 H82 Z" className="glass" />
        <circle cx="28" cy="50" r="9" />
        <circle cx="92" cy="50" r="9" />
      </svg>
      <span className={`drawn-time ${data.leadTime ? '' : 'missing'}`}>{data.leadTime ?? 'no time yet'}</span>
      <span className="drawn-name">{data.name || 'Unnamed transport'} <Badge data={data} /></span>
      <TimeShare data={data} />
    </div>
  )
}

export function ActivityNode({ id, data, selected }: P) {
  const actions = useContext(CanvasActions)
  if (data.stepKind === 'Stock') return <StockNode data={data} selected={selected} />
  if (data.stepKind === 'Transport') return <TransportNode data={data} selected={selected} />
  return (
    <div className={`node activity time-${data.weight} ${selected ? 'selected' : ''}`} data-testid="activity-node">
      <Handles />
      <div className="activity-head">
        <span className="activity-name">{data.name || 'Unnamed activity'}</span>
        {data.number !== undefined && <span className="activity-number">{data.number}</span>}
        <Badge data={data} />
      </div>
      {(data.fn || data.resourceCount != null) && (
        <div className="activity-fn">
          <span>{data.fn}</span>
          {data.resourceCount != null && <span title="People">{data.resourceCount} {data.resourceCount === 1 ? 'person' : 'people'}</span>}
        </div>
      )}
      <Figures data={data} />
      <TimeShare data={data} />
      {(data.childCount ?? 0) > 0 && (
        <button className="steps nodrag" title={data.collapsed ? 'Expand' : 'Open the lower-level model'}
          onClick={() => (data.collapsed ? actions.toggleCollapsed(id) : actions.open(id))}>
          {data.collapsed ? '▸' : '▾'} {data.childCount} {data.childCount === 1 ? 'step' : 'steps'}
          {data.rolledUp ? ' · rolled up' : ''}
        </button>
      )}
      {(data.splitMode || data.joinMode) && (
        <div className="modes">
          {data.joinMode && <span>{data.joinMode === 'All' ? 'waits for all' : 'starts on any'}</span>}
          {data.splitMode && <span>{data.splitMode === 'All' ? 'then every path' : 'then one path'}</span>}
        </div>
      )}
    </div>
  )
}

export function GroupNode({ id, data, selected }: P) {
  const actions = useContext(CanvasActions)
  return (
    <div className={`node group ${selected ? 'selected' : ''}`} data-testid="group-node">
      <Handles />
      <div className="group-head">
        <button className="nodrag" onClick={() => actions.toggleCollapsed(id)} aria-label={`Collapse ${data.name}`}>▾</button>
        <span className="activity-name">{data.name}</span>
        <span className="group-meta">{data.leadTime ?? 'LT not recorded'} · {data.processTime ?? 'PT not recorded'}</span>
        <Badge data={data} />
      </div>
    </div>
  )
}

export function CustomerNode({ data, selected }: P) {
  return (
    <div className={`node customer ${selected ? 'selected' : ''}`}>
      <Handles />
      <svg viewBox="0 0 140 24" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 24 V10 L35 0 V10 L70 0 V10 L105 0 V10 L140 0 V24 Z" />
      </svg>
      <div className="customer-body"><span>{data.name || 'Customer'}</span><span className="activity-number">1</span><Badge data={data} /></div>
    </div>
  )
}

export function PartyNode({ data, selected }: P) {
  // Suppliers and other outside parties are drawn as the factory outline, like the customer.
  return (
    <div className={`node customer party ${selected ? 'selected' : ''}`}>
      <Handles />
      <svg viewBox="0 0 140 24" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 24 V10 L35 0 V10 L70 0 V10 L105 0 V10 L140 0 V24 Z" />
      </svg>
      <div className="customer-body"><span>{data.name || 'Outside party'}</span><Badge data={data} /></div>
    </div>
  )
}

export function SystemNode({ data, selected }: P) {
  return (
    <div className={`node system ${selected ? 'selected' : ''}`}>
      <Handles />
      <span className="node-kind">System</span>
      <span>{data.name || 'Unnamed'}</span>
    </div>
  )
}

export function AnnotationNode({ data, selected }: P) {
  return (
    <div className={`node annotation ${data.annotationKind === 'Improvement' ? 'improvement' : ''} ${selected ? 'selected' : ''}`}>
      <Handles />
      {data.name || 'Note'}
    </div>
  )
}

export function TimelineNode({ data }: P) {
  return (
    <div className={`timeline ${data.stepKind && data.stepKind !== 'Work' ? 'narrow' : ''}`} data-testid="timeline-step">
      <div className="timeline-lt">{data.leadTime ?? '—'}</div>
      <div className="timeline-pt">{data.processTime ?? '—'}</div>
    </div>
  )
}

export function SummaryNode({ data }: P) {
  return (
    <table className="summary" data-testid="summary-box">
      <tbody>
        {data.lines?.map((l) => (
          <tr key={l.label} title={l.reason ?? undefined}>
            <th>{l.label}</th>
            <td className={l.value ? '' : 'missing'}>{l.value ?? 'incomplete'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function TitleNode({ data }: P) {
  const t = data.title
  if (!t) return null
  return (
    <div className="titleblock" data-testid="title-block">
      <strong>{t.organization ?? 'Organization not set'}</strong>
      <span>Value stream map</span>
      <span>{t.value_stream_name ?? 'Value stream not named'}</span>
      <span>Demand rate: {t.demand_rate ?? 'not set'}</span>
      {t.champion && <span>Champion: {t.champion}</span>}
      {t.mapping_date && <span>Mapped: {t.mapping_date}</span>}
    </div>
  )
}

export const nodeTypes = {
  Activity: ActivityNode,
  Group: GroupNode,
  Customer: CustomerNode,
  ExternalParty: PartyNode,
  InformationSystem: SystemNode,
  Annotation: AnnotationNode,
  Timeline: TimelineNode,
  Summary: SummaryNode,
  Title: TitleNode,
}
