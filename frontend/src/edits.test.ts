import { describe, expect, it } from 'vitest'

import type { Bundle, Operation } from './api'
import { Draft, pasteInto } from './edits'
import { readClipboard, readNumber, readTime, showNumber } from './entry'

type Graph = Bundle['graph']
const step = (id: string, extra = {}) => ({ id, type: 'Activity', name: id, level: 1, ...extra })
const work = (source: string, target: string, extra = {}) => ({ id: `${source}-${target}`, type: 'WorkFlow', source, target, ...extra })
const graph = (nodes: object[], edges: object[] = []) => ({ nodes, edges, functions: [] }) as unknown as Graph
const customer = { id: 'c', type: 'Customer', name: 'Customer' }

/** The work flows after applying the operations, as "source>target". */
function flows(g: Graph, ops: Operation[]): string[] {
  const names = new Map((g.nodes ?? []).map((n) => [n.id, n.name]))
  const edges = new Map((g.edges ?? []).map((e) => [e.id, { ...e }]))
  for (const o of ops) {
    if (o.op === 'add_node') names.set(o.node.id as string, o.node.name as string)
    if (o.op === 'add_edge') edges.set(o.edge.id as string, o.edge as never)
    if (o.op === 'update_edge') Object.assign(edges.get(o.id)!, o.changes)
  }
  return [...edges.values()].map((e) => `${names.get(e.source)}>${names.get(e.target)}`).sort()
}

describe('AC-H2 a typed step joins the map', () => {
  it('connects the first step to the customer both ways', () => {
    const g = graph([customer])
    const d = new Draft(g)
    d.addStep('Cut', null, null)
    expect(flows(g, d.ops)).toEqual(['Customer>Cut', 'Cut>Customer'])
  })
  it('puts the next step at the end and moves the delivery to it', () => {
    const g = graph([customer])
    const d = new Draft(g)
    d.addStep('Cut', null, null)
    d.addStep('Pack', null, null)
    expect(flows(g, d.ops)).toEqual(['Customer>Cut', 'Cut>Pack', 'Pack>Customer'])
  })
  it('goes right after the chosen step', () => {
    const g = graph([step('A'), step('B')], [work('A', 'B')])
    const d = new Draft(g)
    d.addStep('N', null, 'A')
    expect(flows(g, d.ops)).toEqual(['A>N', 'N>B'])
  })
  it('starts another path when the chosen step already branches', () => {
    const g = graph([step('A'), step('B'), step('C')], [work('A', 'B'), work('A', 'C')])
    const d = new Draft(g)
    d.addStep('N', null, 'A')
    expect(flows(g, d.ops)).toEqual(['A>B', 'A>C', 'A>N'])
  })
})

describe('AC-H3 inserting on a line', () => {
  it('keeps the branch share at the split and the queue before the next step', () => {
    const queue = { count: 4 }
    const d = new Draft(graph([step('A'), step('B')], [work('A', 'B', { share: 0.4, queue })]))
    d.insertOn('A-B', 'N')
    const moved = d.ops.find((o) => o.op === 'update_edge')
    const added = d.ops.find((o) => o.op === 'add_edge')
    expect(moved && moved.changes).toMatchObject({ queue: null })
    expect(moved && moved.changes).not.toHaveProperty('share')
    expect(added && added.edge).toMatchObject({ target: 'B', queue })
  })
})

describe('AC-H4 reading typed values', () => {
  it('reads times with and without a unit', () => {
    expect(readTime('30 min', 'day')).toEqual({ value: 30, unit: 'min' })
    expect(readTime('2h', 'day')).toEqual({ value: 2, unit: 'h' })
    expect(readTime('1,5 days', 'min')).toEqual({ value: 1.5, unit: 'day' })
    expect(readTime('3', 'day')).toEqual({ value: 3, unit: 'day' })
    for (const bad of ['soon', '2 weeks', '-3 h', '']) expect(readTime(bad, 'day')).toBeNull()
  })
  it('reads and shows numbers', () => {
    expect(readNumber('1,200')).toBe(1200)
    expect(showNumber(6.0833333333)).toBe('6.08')
    expect(showNumber(0.000312)).toBe('0.000312')
  })
  it('clears a recorded range that no longer fits, and says so', () => {
    const d = new Draft(graph([step('A', { lead_time: { value: 5, unit: 'h', minimum: 4, maximum: 6 } })]))
    expect(d.set('A', 'lead_time', '9 h')).toBeNull()
    expect(d.ops[0]).toMatchObject({ changes: { lead_time: { value: 9, unit: 'h', minimum: null, maximum: null } } })
    expect(d.notes).toHaveLength(1)
  })
})

describe('AC-H5 pasting from a spreadsheet', () => {
  it('fills existing steps, adds the rest and connects them', () => {
    const g = graph([customer, step('A')], [work('c', 'A'), work('A', 'c')])
    const p = pasteInto(g, ['A'], 0, 'name', readClipboard('A\tPlant\t2 h\r\nB\tplant\t3 h\r\n'))
    expect(p).toMatchObject({ added: 1, problems: [] })
    expect(flows(g, p.ops)).toEqual(['A>B', 'B>Customer', 'Customer>A'])
    // One team, however it was capitalised.
    expect(p.ops.filter((o) => o.op === 'set_header')).toHaveLength(1)
  })
  it('uses headings for the order of the columns and their units', () => {
    const p = pasteInto(graph([]), [], 0, 'name', readClipboard('Lead time (h)\tStep\tCost\n6\tCut\t10'))
    expect(p.added).toBe(1)
    expect(p.ops.find((o) => o.op === 'update_node')).toMatchObject({ changes: { lead_time: { value: 6, unit: 'h' } } })
    expect(p.problems.join()).toContain('Cost')
  })
  it('leaves out what it cannot read and names it', () => {
    const p = pasteInto(graph([step('A')]), ['A'], 0, 'lead_time', [['soon'], ['4 h']])
    expect(p.ops).toEqual([])
    expect(p.problems.join(' ')).toContain('“soon” is not a time')
    expect(p.problems.join(' ')).toContain('no step name: 1')
  })
  it('keeps line breaks inside a quoted cell in one cell', () => {
    expect(readClipboard('"Cut\nand pack"\t2')).toEqual([['Cut and pack', '2']])
  })
})
