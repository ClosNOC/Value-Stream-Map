// Contextual property inspector. Edits are sent to the server as
// operations; nothing is validated or calculated here.

import { Tag } from './Panels'
import { useEffect, useRef, useState, type ReactNode } from 'react'

import type { Activity, Bundle, CharterScope, Edge, FlowType, GraphNode, Operation } from './api'
import { newId } from './api'
import { BARE_UNIT, Draft } from './edits'
import { readNumber, readTime, showNumber, showTime } from './entry'

interface Props {
  bundle: Bundle
  selected: string | null
  readOnly: boolean
  apply: (ops: Operation[]) => Promise<boolean>
  select: (id: string | null) => void
  open: (id: string) => void
  close: () => void
  /** The step just added: its name is selected, ready to be typed over. */
  justAdded?: string | null
  onNamed?: () => void
}

const UNITS = ['min', 'h', 'day'] as const
const SOURCES = ['DirectObservation', 'SystemData', 'TeamEstimate', 'Assumption'] as const
const SOURCE_LABEL: Record<string, string> = {
  DirectObservation: 'Observed directly', SystemData: 'System data', TeamEstimate: 'Team estimate',
  Assumption: 'Assumption', Derived: 'Derived',
}

function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}

/** A text input that commits on blur or Enter, so one edit is one operation. */
function Text({ value, onCommit, disabled, placeholder, numeric, label, list, startSelected }: {
  value: string | number | null | undefined
  onCommit: (v: string) => void
  disabled?: boolean
  placeholder?: string
  numeric?: boolean
  label?: string
  list?: string
  startSelected?: boolean
}) {
  const initial = value === null || value === undefined ? '' : typeof value === 'number' ? showNumber(value) : String(value)
  const box = useRef<HTMLInputElement>(null)
  const cancelled = useRef(false)
  const [draft, setDraft] = useState(initial)
  useEffect(() => setDraft(initial), [initial])
  useEffect(() => { if (startSelected) box.current?.select() }, [startSelected])
  const commit = () => {
    if (cancelled.current) cancelled.current = false
    else if (draft !== initial) onCommit(draft.trim())
  }
  return (
    <input ref={box} list={list} autoComplete="off" value={draft} disabled={disabled} placeholder={placeholder} aria-label={label}
      inputMode={numeric ? 'decimal' : undefined}
      onChange={(e) => setDraft(e.target.value)} onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur()
        if (e.key === 'Escape') {
          e.stopPropagation()
          cancelled.current = true; setDraft(initial); e.currentTarget.blur()
        }
      }} />
  )
}

function num(v: string): number | null {
  return v === '' ? null : readNumber(v)
}

function DurationField({ label, hint, value, disabled, onChange, onTime }: {
  label: 'Lead time' | 'Process time'
  hint: string
  value: Activity['lead_time']
  disabled: boolean
  onChange: (v: Record<string, unknown> | null) => void
  onTime: (t: { value: number; unit: (typeof UNITS)[number] }) => void
}) {
  const [bad, setBad] = useState<string | null>(null)
  const unit = value?.unit ?? BARE_UNIT[label === 'Lead time' ? 'lead_time' : 'process_time']
  const source = value?.provenance?.source ?? 'TeamEstimate'
  const set = (patch: Record<string, unknown>) => onChange({ ...(value ?? { value: 0, unit }), ...patch })
  return (
    <fieldset className="duration">
      <legend>{label}</legend>
      <div className="row">
        <Text label={`${label} value`} numeric value={value?.value} disabled={disabled} placeholder="not recorded"
          onCommit={(v) => {
            setBad(null)
            if (!v) { onChange(null); return }
            const t = readTime(v, unit)
            if (t) onTime(t); else setBad(v)
          }} />
        <select aria-label={`${label} unit`} value={unit} disabled={disabled || !value} onChange={(e) => value && onTime({ value: value.value, unit: e.target.value as typeof unit })}>
          {UNITS.map((u) => <option key={u} value={u}>{u === 'day' ? 'days' : u}</option>)}
        </select>
      </div>
      {bad ? <span className="field-wrong" role="alert">“{bad}” is not a time. Try 30 min, 2 h or 1.5 days.</span>
        : <span className="field-hint">{hint}</span>}
      {value && (
        <details className="evidence">
          <summary>{SOURCE_LABEL[source]}{(value.minimum != null || value.maximum != null) && `, ${showNumber(value.minimum) || '?'} to ${showNumber(value.maximum) || '?'}`}</summary>
          <div className="row">
            <Text label={`${label} minimum`} numeric value={value.minimum} disabled={disabled} placeholder="lowest"
              onCommit={(v) => set({ minimum: num(v) })} />
            <Text label={`${label} maximum`} numeric value={value.maximum} disabled={disabled} placeholder="highest"
              onCommit={(v) => set({ maximum: num(v) })} />
          </div>
          <select aria-label={`${label} source`} value={source} disabled={disabled || source === 'Derived'}
            onChange={(e) => set({ provenance: { ...(value.provenance ?? {}), source: e.target.value } })}>
            {(source === 'Derived' ? ['Derived'] : SOURCES).map((s) => <option key={s} value={s}>{SOURCE_LABEL[s]}</option>)}
          </select>
          {value.provenance?.note && <p className="field-hint">{value.provenance.note}</p>}
        </details>
      )}
    </fieldset>
  )
}

/** Time that has to stay, such as an inspection or a drying time: all of the step, or a part. */
function FixedTime({ value, readOnly, onChange }: { value: Activity['fixed_time']; readOnly: boolean; onChange: (v: Record<string, unknown> | null) => void }) {
  const [part, setPart] = useState(false)
  const [bad, setBad] = useState<string | null>(null)
  const no = value?.time?.value === 0
  const state = part ? 'part' : no ? 'none' : value?.time ? 'part' : value ? 'all' : 'none'
  return (
    <fieldset className="duration">
      <legend>Does this time have to stay?</legend>
      <select aria-label="Does this time have to stay?" value={state} disabled={readOnly} onChange={(e) => {
        const next = e.target.value
        setBad(null)
        setPart(next === 'part')
        // "No" is kept as an answer, so that nobody is asked again.
        if (next === 'none') onChange({ time: { value: 0, unit: 'min' } })
        if (next === 'all') onChange({ reason: value?.reason ?? null })
      }}>
        <option value="none">No, it can change</option>
        <option value="all">Yes, all of it</option>
        <option value="part">Yes, a part of it</option>
      </select>
      {state === 'part' && (
        <Text label="How much has to stay" value={value?.time && !no ? showTime(value.time) : ''} disabled={readOnly} placeholder="How much? e.g. 30 min" startSelected={part}
          onCommit={(v) => {
            const t = readTime(v, 'min')
            if (!t || t.value <= 0) { setBad(v); return }
            setBad(null); setPart(false)
            onChange({ reason: value?.reason ?? null, time: t })
          }} />
      )}
      {value && !no && <Text label="Why it has to stay" value={value.reason} disabled={readOnly} placeholder="Why? e.g. food safety rule"
        onCommit={(v) => onChange({ ...value, reason: v || null })} />}
      {bad !== null ? <span className="field-wrong" role="alert">“{bad}” is not a time. Try 30 min, 2 h or 1.5 days.</span>
        : <span className="field-hint">A required inspection or a drying time, for example. The app will not suggest cutting it.</span>}
    </fieldset>
  )
}

/** Whether the work of a step adds value for the customer: all of it, a part, or none. */
function ValueTime({ value, readOnly, onChange }: { value: Activity['value_time']; readOnly: boolean; onChange: (v: Record<string, unknown> | null) => void }) {
  const [part, setPart] = useState(false)
  const [bad, setBad] = useState<string | null>(null)
  const no = value?.time?.value === 0
  const state = part ? 'part' : !value ? '' : no ? 'none' : value.time ? 'part' : 'all'
  return (
    <fieldset className="duration">
      <legend>Does it add value for the customer?</legend>
      <select aria-label="Does it add value for the customer?" value={state} disabled={readOnly} onChange={(e) => {
        const next = e.target.value
        setBad(null)
        setPart(next === 'part')
        if (next === '') onChange(null)
        if (next === 'none') onChange({ time: { value: 0, unit: 'min' } })
        if (next === 'all') onChange({ time: null })
      }}>
        <option value="">Not answered</option>
        <option value="all">Yes, all the hands-on work</option>
        <option value="part">Yes, a part of it</option>
        <option value="none">No</option>
      </select>
      {state === 'part' && (
        <Text label="How much adds value" value={value?.time && !no ? showTime(value.time) : ''} disabled={readOnly} placeholder="How much? e.g. 30 min" startSelected={part}
          onCommit={(v) => {
            const t = readTime(v, 'min')
            if (!t || t.value <= 0) { setBad(v); return }
            setBad(null); setPart(false)
            onChange({ time: t })
          }} />
      )}
      {bad !== null ? <span className="field-wrong" role="alert">“{bad}” is not a time. Try 30 min, 2 h or 1.5 days.</span>
        : <span className="field-hint">It does when it changes the product in a way the customer wants. Moving, checking and waiting usually do not.</span>}
    </fieldset>
  )
}

function ConnectFrom({ nodeId, bundle, apply }: { nodeId: string; bundle: Bundle; apply: Props['apply'] }) {
  const others = (bundle.graph.nodes ?? []).filter((n) => n.id !== nodeId && n.type !== 'Annotation')
  const [target, setTarget] = useState('')
  const [flowType, setFlowType] = useState<FlowType>('WorkFlow')
  return (
    <section className="connect">
      <h4>Add a flow from here</h4>
      <div className="row">
        <select aria-label="Flow target" value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="">Choose a target…</option>
          {others.map((n) => <option key={n.id} value={n.id}>{n.name || n.id}</option>)}
        </select>
        <select aria-label="Flow type" value={flowType} onChange={(e) => setFlowType(e.target.value as FlowType)}>
          <option value="WorkFlow">Work</option>
          <option value="MaterialFlow">Material</option>
          <option value="InformationFlow">Information</option>
        </select>
      </div>
      <button disabled={!target} onClick={() => {
        apply([{ op: 'add_edge', edge: { id: newId('e'), type: flowType, source: nodeId, target } }])
        setTarget('')
      }}>Add flow</button>
    </section>
  )
}

function ActivityForm({ node, bundle, readOnly, apply, select, open, justAdded, onNamed }: Props & { node: Activity }) {
  const graph = bundle.graph
  const update = (changes: Record<string, unknown>) => apply([{ op: 'update_node', id: node.id, changes }])
  const children = bundle.views.topology.nodes.filter((n) => n.parent === node.id)
  /** The same edit as in the table, so both read and store a value the same way. */
  const draft = (edit: (d: Draft) => void) => { const d = new Draft(graph); edit(d); apply(d.ops) }
  const flows = (graph.edges ?? []).filter((e) => e.type === 'WorkFlow' && !e.is_rework)
  const isStep = (id: string) => graph.nodes?.some((n) => n.id === id && n.type === 'Activity')
  const splits = node.split_mode || flows.filter((e) => e.source === node.id && isStep(e.target)).length > 1
  const joins = node.join_mode || flows.filter((e) => e.target === node.id && isStep(e.source)).length > 1
  const fresh = justAdded === node.id
  useEffect(() => { if (fresh) onNamed?.() }, [fresh, onNamed])
  const metrics = bundle.analysis.activity_metrics.filter((m) => m.scope_id === node.id)

  const addStep = async () => {
    const id = newId('a')
    const ok = await apply([
      { op: 'add_node', node: { id, type: 'Activity', name: 'New step', level: (node.level ?? 1) + 1 } },
      { op: 'add_edge', edge: { id: newId('c'), type: 'Contains', source: node.id, target: id } },
    ])
    if (ok) open(node.id)
  }

  const reasons = bundle.targets.filter((t) => t.category !== 'data' && t.entity_ids[0] === node.id)
  return (
    <>
      {reasons.length > 0 && <div className="step-reasons" role="note">{reasons.map((t) => <p key={t.title}><strong>{t.title.slice(t.title.lastIndexOf(': ') + 2)}.</strong> {t.evidence}</p>)}</div>}
      <Field label="Name" hint="Verb plus noun, for example “Enter order”">
        <Text label="Name" value={node.name} disabled={readOnly} startSelected={fresh} onCommit={(v) => update({ name: v })} />
      </Field>
      <Field label="Team">
        <Text label="Team" list="inspector-teams" value={graph.functions?.find((f) => f.id === node.function_id)?.name} disabled={readOnly}
          placeholder="choose or type a new one" onCommit={(v) => draft((d) => d.set(node.id, 'team', v))} />
        <datalist id="inspector-teams">{(graph.functions ?? []).map((f) => <option key={f.id} value={f.name} />)}</datalist>
      </Field>
      {children.length > 0 && (
        <Field label="Metrics come from">
          <select aria-label="Metrics come from" value={node.metric_origin ?? 'Entered'} disabled={readOnly}
            onChange={(e) => update({ metric_origin: e.target.value })}>
            <option value="Entered">Values entered here</option>
            <option value="RolledUpFromChildren">Roll-up of the steps inside</option>
          </select>
        </Field>
      )}
      <DurationField label="Lead time" hint="From arriving to finished, waiting included" value={node.lead_time} disabled={readOnly}
        onChange={(v) => update({ lead_time: v })} onTime={(t) => draft((d) => d.setTime(node.id, 'lead_time', t))} />
      <DurationField label="Process time" hint="Hands-on work only" value={node.process_time} disabled={readOnly}
        onChange={(v) => update({ process_time: v })} onTime={(t) => draft((d) => d.setTime(node.id, 'process_time', t))} />
      <FixedTime key={node.id} value={node.fixed_time} readOnly={readOnly} onChange={(v) => update({ fixed_time: v })} />
      <ValueTime key={`v-${node.id}`} value={node.value_time} readOnly={readOnly} onChange={(v) => update({ value_time: v })} />
      <Field label="Usable as received (%C&A)" hint="Out of 100 items, how many arrive complete and correct">
        <Text label="Usable as received (%C&A)" numeric value={node.percent_complete_accurate?.percent} disabled={readOnly} placeholder="not recorded"
          onCommit={(v) => { const n = num(v); update({ percent_complete_accurate: n === null ? null : { ...(node.percent_complete_accurate ?? {}), percent: n } }) }} />
      </Field>
      {(splits || joins) && <div className="row">
        {splits && <Field label="Outgoing work">
          <select aria-label="Outgoing work" value={node.split_mode ?? ''} disabled={readOnly} onChange={(e) => update({ split_mode: e.target.value || null })}>
            <option value="">Single path</option>
            <option value="All">All paths (parallel)</option>
            <option value="OneOf">One path (branching)</option>
          </select>
        </Field>}
        {joins && <Field label="Incoming work">
          <select aria-label="Incoming work" value={node.join_mode ?? ''} disabled={readOnly} onChange={(e) => update({ join_mode: e.target.value || null })}>
            <option value="">Single path</option>
            <option value="All">Waits for all</option>
            <option value="Any">Starts on any</option>
          </select>
        </Field>}
      </div>}
      <MoreDetails>
      <div className="row">
        <Field label="People">
          <Text label="People" numeric value={node.resource_count} disabled={readOnly} onCommit={(v) => update({ resource_count: num(v) })} />
        </Field>
        <Field label="Unit of work">
          <Text label="Unit of work" value={node.unit_of_work} disabled={readOnly} onCommit={(v) => update({ unit_of_work: v || null })} />
        </Field>
      </div>
      <Field label="Location">
        <Text label="Location" value={node.location} disabled={readOnly} onCommit={(v) => update({ location: v || null })} />
      </Field>

      <Field label="Drawn as" hint="Changes the symbol on the map, not any calculation.">
        <select aria-label="Drawn as" value={node.step_kind ?? 'Work'} disabled={readOnly} onChange={(e) => update({ step_kind: e.target.value })}>
          <option value="Work">A step of work (box)</option>
          <option value="Stock">Stock sitting and waiting (triangle)</option>
          <option value="Transport">A move between places (truck)</option>
        </select>
      </Field>

      <h4>Control and risk</h4>
      <Field label="How it is controlled">
        <Text label="Control" value={node.control} disabled={readOnly} onCommit={(v) => update({ control: v || null })} />
      </Field>
      <Field label="What can go wrong">
        <Text label="Risk" value={node.risk} disabled={readOnly} onCommit={(v) => update({ risk: v || null })} />
      </Field>
      <div className="row">
        <Field label="Risk level">
          <select aria-label="Risk level" value={node.risk_level ?? ''} disabled={readOnly} onChange={(e) => update({ risk_level: e.target.value || null })}>
            <option value="">Not rated</option>
            <option value="Low">Low</option>
            <option value="Medium">Medium</option>
            <option value="High">High</option>
          </select>
        </Field>
      </div>
      <fieldset className="duration">
        <legend>Capacity limit</legend>
        <div className="row">
          <Text label="Capacity quantity" numeric value={node.throughput_limit?.quantity} disabled={readOnly} placeholder="most it can do"
            onCommit={(v) => { const n = num(v); update({ throughput_limit: n === null ? null : { unit_of_work: node.throughput_limit?.unit_of_work ?? node.unit_of_work ?? 'item', period: node.throughput_limit?.period ?? 'day', quantity: n } }) }} />
          <Text label="Capacity unit" value={node.throughput_limit?.unit_of_work} disabled={readOnly || !node.throughput_limit} placeholder="unit"
            onCommit={(v) => v && update({ throughput_limit: { ...node.throughput_limit!, unit_of_work: v } })} />
          <select aria-label="Capacity period" value={node.throughput_limit?.period ?? 'day'} disabled={readOnly || !node.throughput_limit}
            onChange={(e) => update({ throughput_limit: { ...node.throughput_limit!, period: e.target.value } })}>
            {['day', 'week', 'month', 'quarter', 'year'].map((p) => <option key={p} value={p}>per {p}</option>)}
          </select>
        </div>
        <span className="field-hint">For a step with a fixed limit, such as inspection slots. Compared with the demand reaching it.</span>
      </fieldset>

      {metrics.length > 0 && (
        <section className="derived">
          <h4>Calculated for this activity <Tag tag="X" /></h4>
          {metrics.map((m) => (
            <div className="kv" key={m.id}><span>{m.label}</span><span>{m.display ?? m.state}</span></div>
          ))}
        </section>
      )}

      {!readOnly && <ConnectFrom nodeId={node.id} bundle={bundle} apply={apply} />}
      </MoreDetails>

      <div className="actions">
        {children.length > 0
          ? <button onClick={() => open(node.id)}>Open {children.length} {children.length === 1 ? 'step' : 'steps'}</button>
          : !readOnly && <button onClick={addStep}>Add a step inside</button>}
        {!readOnly && <button className="danger" onClick={() => { apply([{ op: 'remove_node', id: node.id }]); select(null) }}>Delete</button>}
      </div>
    </>
  )
}

/** Everything beyond the basics. Stays open or closed as it was left. */
function MoreDetails({ children }: { children: ReactNode }) {
  const [open] = useState(() => window.localStorage?.getItem('vsm.details') === 'open')
  return (
    <details className="more-details" open={open}
      onToggle={(e) => { if (e.target === e.currentTarget) window.localStorage?.setItem('vsm.details', e.currentTarget.open ? 'open' : 'closed') }}>
      <summary>More about this step</summary>
      <div className="more-details-body">{children}</div>
    </details>
  )
}

function OtherNodeForm({ node, bundle, readOnly, apply, select }: Props & { node: GraphNode }) {
  const update = (changes: Record<string, unknown>) => apply([{ op: 'update_node', id: node.id, changes }])
  const kind = (node as { kind?: string }).kind
  return (
    <>
      <Field label="Name"><Text label="Name" value={node.name} disabled={readOnly} onCommit={(v) => update({ name: v })} /></Field>
      {node.type === 'Annotation' && (
        <Field label="Kind">
          <select aria-label="Kind" value={kind ?? 'Note'} disabled={readOnly} onChange={(e) => update({ kind: e.target.value })}>
            <option value="Note">Note</option>
            <option value="Improvement">Improvement</option>
          </select>
        </Field>
      )}
      <Field label="Note"><Text label="Note" value={node.note} disabled={readOnly} onCommit={(v) => update({ note: v || null })} /></Field>
      {!readOnly && node.type !== 'Annotation' && <ConnectFrom nodeId={node.id} bundle={bundle} apply={apply} />}
      {!readOnly && (
        <div className="actions">
          <button className="danger" onClick={() => { apply([{ op: 'remove_node', id: node.id }]); select(null) }}>Delete</button>
        </div>
      )}
    </>
  )
}

const FLOW_LABEL: Record<string, string> = { WorkFlow: 'Work flow', MaterialFlow: 'Material flow', InformationFlow: 'Information flow', Contains: 'Contains' }

function EdgeForm({ edge, bundle, readOnly, apply, select }: Props & { edge: Edge }) {
  const update = (changes: Record<string, unknown>) => apply([{ op: 'update_edge', id: edge.id, changes }])
  const name = (id: string) => bundle.graph.nodes?.find((n) => n.id === id)?.name || id
  const q = edge.queue
  const setQueue = (patch: Record<string, unknown>) => {
    const next = { ...(q ?? {}), ...patch }
    const empty = next.count == null && !next.wait_time && !next.unit_of_work && !next.note
    update({ queue: empty ? null : next })
  }
  return (
    <>
      <p className="edge-ends">{name(edge.source)} → {name(edge.target)}</p>
      {edge.type === 'WorkFlow' && (
        <>
          <Field label="Share of items taking this path" hint="Between 0 and 1; used at a branching point">
            <Text label="Share" numeric value={edge.share} disabled={readOnly} onCommit={(v) => update({ share: num(v) })} />
          </Field>
          <label className="check">
            <input type="checkbox" checked={edge.is_rework ?? false} disabled={readOnly} onChange={(e) => update({ is_rework: e.target.checked })} />
            Sends work back for rework
          </label>
        </>
      )}
      {edge.type === 'InformationFlow' && (
        <Field label="Medium">
          <select aria-label="Medium" value={edge.medium ?? ''} disabled={readOnly} onChange={(e) => update({ medium: e.target.value || null })}>
            <option value="">Not set</option>
            <option value="Manual">Manual</option>
            <option value="Electronic">Electronic</option>
          </select>
        </Field>
      )}
      {edge.type !== 'InformationFlow' && (
        <fieldset className="duration">
          <legend>Queue at this hand-off</legend>
          <div className="row">
            <Text label="Queue count" numeric value={q?.count} disabled={readOnly} placeholder="items waiting" onCommit={(v) => setQueue({ count: num(v) })} />
            <Text label="Queue unit" value={q?.unit_of_work} disabled={readOnly} placeholder="unit" onCommit={(v) => setQueue({ unit_of_work: v || null })} />
          </div>
          <div className="row">
            <Text label="Queue wait" numeric value={q?.wait_time?.value} disabled={readOnly} placeholder="wait time"
              onCommit={(v) => { const n = num(v); setQueue({ wait_time: n === null ? null : { value: n, unit: q?.wait_time?.unit ?? 'h' } }) }} />
            <select aria-label="Queue wait unit" value={q?.wait_time?.unit ?? 'h'} disabled={readOnly || !q?.wait_time}
              onChange={(e) => setQueue({ wait_time: { ...q!.wait_time!, unit: e.target.value } })}>
              {UNITS.map((u) => <option key={u} value={u}>{u === 'day' ? 'days' : u}</option>)}
            </select>
          </div>
          <span className="field-hint">The wait is shown on the map and is not added to any total.</span>
        </fieldset>
      )}
      <Field label="Note"><Text label="Note" value={edge.note} disabled={readOnly} onCommit={(v) => update({ note: v || null })} /></Field>
      {!readOnly && (
        <div className="actions">
          <button className="danger" onClick={() => { apply([{ op: 'remove_edge', id: edge.id }]); select(null) }}>Delete</button>
        </div>
      )}
    </>
  )
}

function ModelForm({ bundle, readOnly, apply }: Props) {
  const g = bundle.graph
  const scope: CharterScope = bundle.scope ?? {}
  const header = (patch: Record<string, unknown>) => apply([{ op: 'set_header', ...patch }])
  const setScope = (patch: Partial<CharterScope>) => apply([{ op: 'set_scope', scope: { ...scope, ...patch } }])
  const title = g.title_block ?? {}
  const demand = scope.demand_rate
  const [fn, setFn] = useState('')
  return (
    <>
      <h4>Title block</h4>
      <Field label="Organization"><Text label="Organization" value={title.organization} disabled={readOnly} onCommit={(v) => header({ title_block: { ...title, organization: v || null } })} /></Field>
      <Field label="Value stream name"><Text label="Value stream name" value={title.value_stream_name} disabled={readOnly} onCommit={(v) => header({ title_block: { ...title, value_stream_name: v || null } })} /></Field>
      <Field label="Champion"><Text label="Champion" value={title.champion} disabled={readOnly} onCommit={(v) => header({ title_block: { ...title, champion: v || null } })} /></Field>

      <h4>Working-time calendar</h4>
      <Field label="Hours per day" hint="Used to convert days to minutes. The activity ratio depends on it.">
        <Text label="Hours per day" numeric value={g.calendar?.hours_per_day ?? 8} disabled={readOnly}
          onCommit={(v) => { const n = num(v); if (n) header({ calendar: { ...(g.calendar ?? {}), hours_per_day: n } }) }} />
      </Field>

      <h4>Functions</h4>
      <ul className="plain">
        {(g.functions ?? []).map((f) => (
          <li key={f.id}>{f.name}
            {!readOnly && <button className="link" aria-label={`Remove ${f.name}`} onClick={() => header({ functions: (g.functions ?? []).filter((x) => x.id !== f.id) })}>remove</button>}
          </li>
        ))}
      </ul>
      {!readOnly && (
        <div className="row">
          <input aria-label="New function" value={fn} placeholder="Add a function" onChange={(e) => setFn(e.target.value)} />
          <button disabled={!fn.trim()} onClick={() => { header({ functions: [...(g.functions ?? []), { id: newId('f'), name: fn.trim() }] }); setFn('') }}>Add</button>
        </div>
      )}

      <h4>Charter scope</h4>
      <Field label="First step"><Text label="First step" value={scope.first_step} disabled={readOnly} onCommit={(v) => setScope({ first_step: v || null })} /></Field>
      <Field label="Last step"><Text label="Last step" value={scope.last_step} disabled={readOnly} onCommit={(v) => setScope({ last_step: v || null })} /></Field>
      <fieldset className="duration">
        <legend>Demand rate</legend>
        <div className="row">
          <Text label="Demand quantity" numeric value={demand?.quantity} disabled={readOnly} placeholder="quantity"
            onCommit={(v) => { const n = num(v); setScope({ demand_rate: n === null ? null : { unit_of_work: demand?.unit_of_work ?? 'item', period: demand?.period ?? 'day', ...demand, quantity: n } }) }} />
          <Text label="Demand unit" value={demand?.unit_of_work} disabled={readOnly || !demand} placeholder="unit of work"
            onCommit={(v) => v && setScope({ demand_rate: { ...demand!, unit_of_work: v } })} />
          <select aria-label="Demand period" value={demand?.period ?? 'day'} disabled={readOnly || !demand}
            onChange={(e) => setScope({ demand_rate: { ...demand!, period: e.target.value as 'day' } })}>
            {['day', 'week', 'month', 'quarter', 'year'].map((p) => <option key={p} value={p}>per {p}</option>)}
          </select>
        </div>
      </fieldset>
      <Field label="Improvement time frame (months)">
        <Text label="Improvement time frame" numeric value={scope.improvement_time_frame_months} disabled={readOnly} onCommit={(v) => setScope({ improvement_time_frame_months: num(v) })} />
      </Field>
      <Field label="Included conditions" hint="One per line">
        <ListText label="Included conditions" value={scope.included_conditions ?? []} disabled={readOnly} onCommit={(v) => setScope({ included_conditions: v })} />
      </Field>
      <Field label="Excluded conditions" hint="One per line">
        <ListText label="Excluded conditions" value={scope.excluded_conditions ?? []} disabled={readOnly} onCommit={(v) => setScope({ excluded_conditions: v })} />
      </Field>
      {(scope.boundaries ?? []).length > 0 && (
        <>
          <h4>Boundaries</h4>
          <ul className="plain">{scope.boundaries!.map((b, i) => <li key={i}>{b.statement}</li>)}</ul>
        </>
      )}
    </>
  )
}

function ListText({ value, onCommit, disabled, label }: { value: string[]; onCommit: (v: string[]) => void; disabled: boolean; label: string }) {
  const initial = value.join('\n')
  const [draft, setDraft] = useState(initial)
  useEffect(() => setDraft(initial), [initial])
  return (
    <textarea aria-label={label} rows={2} value={draft} disabled={disabled} onChange={(e) => setDraft(e.target.value)}
      onBlur={() => { if (draft !== initial) onCommit(draft.split('\n').map((s) => s.trim()).filter(Boolean)) }} />
  )
}

const KIND_LABEL: Record<string, string> = {
  Activity: 'Step', Customer: 'Customer', ExternalParty: 'External party',
  InformationSystem: 'Information system', Annotation: 'Annotation',
}

export function Inspector(props: Props) {
  const { bundle, selected } = props
  const node = bundle.graph.nodes?.find((n) => n.id === selected)
  const edge = bundle.graph.edges?.find((e) => e.id === selected)
  let heading = 'Map settings'
  if (node) heading = KIND_LABEL[node.type ?? 'Activity']
  if (edge) heading = FLOW_LABEL[edge.type]
  return (
    <aside className="inspector" aria-label="Properties">
      <header>
        <h3>{heading}</h3>
        <button className="link" onClick={props.close} title="Close (Esc)">Close</button>
      </header>
      {props.readOnly && <p className="notice">This version is locked and cannot be changed.</p>}
      {node?.type === 'Activity' && <ActivityForm key={node.id} {...props} node={node as Activity} />}
      {node && node.type !== 'Activity' && <OtherNodeForm key={node.id} {...props} node={node} />}
      {edge && <EdgeForm key={edge.id} {...props} edge={edge} />}
      {!node && !edge && <ModelForm {...props} />}
    </aside>
  )
}
