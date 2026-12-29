// Turns what a person does (add the next step, insert one on a line, fill in a table) into
// the server's operations. Nothing here is validated or calculated: the server does both.

import type { Activity, Bundle, Edge, Operation, StepKind } from './api'
import { newId } from './api'
import { readNumber, readPercent, readTime, type Unit } from './entry'

export type Column = 'name' | 'team' | 'lead_time' | 'process_time' | 'quality' | 'people' | 'location'
export const COLUMNS: Column[] = ['name', 'team', 'lead_time', 'process_time', 'quality', 'people', 'location']

/** The unit a bare number is read in, when the step has no time yet. */
export const BARE_UNIT = { lead_time: 'day', process_time: 'min' } as const

const NEW_NAME: Record<StepKind, string> = { Work: 'New step', Stock: 'New stock', Transport: 'New transport' }

type Graph = Bundle['graph']

/** A working copy of the parts of a map that edits touch, collecting the operations made. */
export class Draft {
  ops: Operation[] = []
  notes: string[] = []
  private activities: Activity[]
  private edges: Edge[]
  private functions: NonNullable<Graph['functions']>
  private customers: string[]

  constructor(graph: Graph) {
    this.activities = (graph.nodes ?? []).filter((n) => n.type === 'Activity') as Activity[]
    this.edges = [...(graph.edges ?? [])]
    this.functions = [...(graph.functions ?? [])]
    this.customers = (graph.nodes ?? []).filter((n) => n.type === 'Customer').map((n) => n.id)
  }

  activity(id: string) { return this.activities.find((a) => a.id === id) }

  private inScope(scope: string | null): Activity[] {
    const parent = new Map(this.edges.filter((e) => e.type === 'Contains').map((e) => [e.target, e.source]))
    return this.activities.filter((a) => (parent.get(a.id) ?? null) === scope)
  }

  /** The onward work flows from a step to other steps. */
  private onward(id: string): Edge[] {
    const steps = new Set(this.activities.map((a) => a.id))
    return this.edges.filter((e) => e.type === 'WorkFlow' && !e.is_rework && e.source === id && steps.has(e.target))
  }

  /** The step a new one follows when none is chosen: the last with nothing after it. */
  last(scope: string | null): string | null {
    const steps = this.inScope(scope)
    return (steps.filter((a) => this.onward(a.id).length === 0).at(-1) ?? steps.at(-1))?.id ?? null
  }

  private addEdge(edge: Partial<Edge> & Pick<Edge, 'type' | 'source' | 'target'>) {
    const full = { id: newId('e'), ...edge } as Edge
    this.edges.push(full)
    this.ops.push({ op: 'add_edge', edge: { ...full } })
  }

  private updateEdge(id: string, changes: Partial<Edge>) {
    this.edges = this.edges.map((e) => (e.id === id ? { ...e, ...changes } : e))
    this.ops.push({ op: 'update_edge', id, changes: { ...changes } })
  }

  private addActivity(name: string | null, kind: StepKind, scope: string | null): string {
    const id = newId('a')
    const level = scope ? (this.activity(scope)?.level ?? 1) + 1 : 1
    const node = { id, type: 'Activity', name: name ?? NEW_NAME[kind], level, ...(kind === 'Work' ? {} : { step_kind: kind }) }
    this.activities.push(node as unknown as Activity)
    this.ops.push({ op: 'add_node', node })
    if (scope) this.addEdge({ type: 'Contains', source: scope, target: id })
    return id
  }

  /** Add a step and connect it: after the step given, or at the end. */
  addStep(name: string | null, scope: string | null, after: string | null, kind: StepKind = 'Work'): string {
    const chosen = this.inScope(scope).some((a) => a.id === after) ? after : null
    const before = chosen ?? this.last(scope)
    if (chosen) {
      const onward = this.onward(chosen)
      if (onward.length === 1) return this.insertOn(onward[0].id, name, kind)
    }
    const id = this.addActivity(name, kind, scope)
    if (!before) {
      // The first step: the customer asks for it, and receives what comes out.
      if (!scope && this.customers.length === 1) {
        this.addEdge({ type: 'WorkFlow', source: this.customers[0], target: id })
        this.addEdge({ type: 'WorkFlow', source: id, target: this.customers[0] })
      }
      return id
    }
    // At the end, the delivery to the customer now leaves from the new step.
    if (this.onward(before).length === 0) {
      const deliveries = this.edges.filter((e) => e.source === before && this.customers.includes(e.target)
        && e.type !== 'InformationFlow' && !e.is_rework)
      for (const e of deliveries) this.updateEdge(e.id, { source: id })
    }
    this.addEdge({ type: 'WorkFlow', source: before, target: id })
    return id
  }

  /** Put a new step on an existing line. What waits at the line keeps waiting before its target. */
  insertOn(edgeId: string, name: string | null, kind: StepKind = 'Work'): string {
    const edge = this.edges.find((e) => e.id === edgeId)!
    const scope = this.edges.find((e) => e.type === 'Contains' && e.target === edge.source)?.source ?? null
    const id = this.addActivity(name, kind, scope)
    this.updateEdge(edge.id, edge.queue ? { target: id, queue: null } : { target: id })
    this.addEdge({ type: edge.type, source: id, target: edge.target, ...(edge.queue ? { queue: edge.queue } : {}) })
    return id
  }

  private update(id: string, changes: Record<string, unknown>) {
    this.activities = this.activities.map((a) => (a.id === id ? { ...a, ...changes } as Activity : a))
    this.ops.push({ op: 'update_node', id, changes })
  }

  /** Put what was typed into one cell. Returns what is wrong with it, or null. */
  set(id: string, column: Column, text: string): string | null {
    const step = this.activity(id)
    if (!step) return 'That step is no longer on the map.'
    const t = text.trim()
    switch (column) {
      case 'name':
        if (!t) return 'A step needs a name.'
        this.update(id, { name: t })
        return null
      case 'location':
        this.update(id, { location: t || null })
        return null
      case 'team':
        this.update(id, { function_id: t ? this.team(t) : null })
        return null
      case 'people': {
        const n = t ? readNumber(t) : null
        if (t && (n === null || !Number.isInteger(n))) return `“${t}” is not a whole number of people.`
        this.update(id, { resource_count: n })
        return null
      }
      case 'quality': {
        const n = t ? readPercent(t) : null
        if (t && n === null) return `“${t}” is not a percentage from 0 to 100.`
        this.update(id, { percent_complete_accurate: n === null ? null : { ...(step.percent_complete_accurate ?? {}), percent: n } })
        return null
      }
      default: {
        if (!t) { this.update(id, { [column]: null }); return null }
        const time = readTime(t, step[column]?.unit ?? BARE_UNIT[column])
        if (!time) return `“${t}” is not a time. Try 30 min, 2 h or 1.5 days.`
        this.setTime(id, column, time)
        return null
      }
    }
  }

  setTime(id: string, column: 'lead_time' | 'process_time', time: { value: number; unit: Unit }) {
    const step = this.activity(id)!
    const old = step[column]
    const next: Record<string, unknown> = { ...(old ?? {}), ...time }
    // A value typed by a person is no longer derived from others.
    if (old?.provenance?.source === 'Derived') delete next.provenance
    // A recorded range that the new value or unit no longer fits says nothing any more.
    const { minimum: low, maximum: high } = old ?? {}
    const misfit = (low != null || high != null)
      && (old!.unit !== time.unit || (low != null && low > time.value) || (high != null && high < time.value))
    if (misfit) {
      next.minimum = null
      next.maximum = null
      this.notes.push(`The lowest and highest ${column === 'lead_time' ? 'lead time' : 'process time'} of “${step.name}” no longer fit the new value, so they were cleared.`)
    }
    this.update(id, { [column]: next })
  }

  /** The id of a team by name, adding it to the map when it is new. */
  private team(name: string): string {
    const known = this.functions.find((f) => f.name.toLowerCase() === name.toLowerCase())
    if (known) return known.id
    const id = newId('f')
    this.functions = [...this.functions, { id, name }]
    this.ops.push({ op: 'set_header', functions: this.functions })
    return id
  }
}

const HEADINGS: [RegExp, Column][] = [
  [/lead ?time|\blt\b|elapsed/, 'lead_time'],
  [/process(ing)? ?time|\bpt\b|hands|cycle/, 'process_time'],
  [/c&a|complete|quality|usable/, 'quality'],
  [/people|staff|operators|headcount/, 'people'],
  [/team|function|department/, 'team'],
  [/location|\bsite\b/, 'location'],
  [/^(steps?|activity|activities|process|operation|name|process step)( name)?$/, 'name'],
]
const headingOf = (cell: string) => HEADINGS.find(([re]) => re.test(cell.toLowerCase().trim()))?.[1] ?? null
const unitIn = (cell: string): Unit | undefined => {
  const word = cell.toLowerCase().match(/\b(mins?|minutes|h|hrs?|hours|d|days)\b/)?.[1]
  return word ? readTime(`1 ${word}`, 'min')?.unit : undefined
}

export interface Pasted { ops: Operation[]; added: number; filled: number; problems: string[] }

/** Spread a block copied from a spreadsheet over the table, adding steps below the last row. */
export function pasteInto(graph: Graph, rowIds: string[], startRow: number, startColumn: Column, cells: string[][]): Pasted {
  const draft = new Draft(graph)
  const from = COLUMNS.indexOf(startColumn)
  const width = Math.max(...cells.map((r) => r.length))
  let columns: (Column | null)[] = Array.from({ length: width }, (_, i) => COLUMNS[from + i] ?? null)
  const units: (Unit | undefined)[] = []
  const problems: string[] = []
  let rows = cells

  // A first row of headings says which column is which, and often the unit.
  const headings = cells[0].map(headingOf)
  const found = headings.filter(Boolean).length
  if (cells.length > 1 && (found >= 2 || (found === 1 && width === 1))) {
    columns = Array.from({ length: width }, (_, i) => headings[i] ?? null)
    cells[0].forEach((c, i) => { units[i] = unitIn(c) })
    rows = cells.slice(1)
    const skipped = cells[0].filter((c, i) => c && !headings[i])
    if (skipped.length) problems.push(`These columns were not recognised and were left out: ${skipped.join(', ')}.`)
  } else if (from + width > COLUMNS.length) {
    problems.push('The block was wider than the table. The extra columns were left out.')
  }

  const nameAt = columns.indexOf('name')
  let added = 0
  let filled = 0
  let homeless = 0
  rows.forEach((row, r) => {
    let id: string | undefined = rowIds[startRow + r]
    const name = nameAt >= 0 ? row[nameAt] : ''
    if (!id) {
      if (!name) { homeless++; return }
      id = draft.addStep(name, null, null)
      added++
    } else if (name && name !== draft.activity(id)?.name) {
      draft.set(id, 'name', name)
      filled++
    }
    const step = id
    row.forEach((cell, i) => {
      const column = columns[i]
      if (!cell || !column || column === 'name') return
      if ((column === 'lead_time' || column === 'process_time') && draft.activity(step)?.metric_origin === 'RolledUpFromChildren') {
        problems.push(`“${draft.activity(step)!.name}” takes its times from the steps inside it, so the pasted time was left out.`)
        return
      }
      const withUnit = units[i] && /^[\d.,\s]+$/.test(cell) ? `${cell} ${units[i]}` : cell
      const wrong = draft.set(step, column, withUnit)
      if (wrong) problems.push(`${draft.activity(step)?.name}: ${wrong}`)
      else filled++
    })
  })
  if (homeless) problems.push(`Rows left out because they had no step name: ${homeless}.`)
  return { ops: draft.ops, added, filled, problems: [...problems, ...draft.notes] }
}

/** Saves a time typed in place. Answers what was wrong with it, or null. */
export async function saveTime(change: (make: (b: Bundle) => Operation[]) => Promise<boolean>, id: string,
  column: 'lead_time' | 'process_time', text: string): Promise<string | null> {
  let wrong: string | null = null
  const ok = await change((b) => {
    const draft = new Draft(b.graph)
    wrong = draft.set(id, column, text)
    return wrong ? [] : draft.ops
  })
  return wrong ?? (ok ? null : 'This was not saved.')
}
