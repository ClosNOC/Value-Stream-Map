import { describe, expect, it } from 'vitest'

import type { ModelGraph, Operation } from './api'
import { overwrites } from './merge'

const map = (name: string, hours: number, extra: object[] = []) => ({
  graph: { nodes: [{ id: 'a', type: 'Activity', name, lead_time: { value: hours, unit: 'h' } }, ...extra], edges: [] } as unknown as ModelGraph, scope: null,
})
const time: Operation[] = [{ op: 'update_node', id: 'a', changes: { lead_time: { value: 9, unit: 'h' } } }]

describe('AC-H27: an edit on a map that someone else changed', () => {
  it('goes in when they changed something else', () => {
    expect(overwrites(time, map('Pack', 2), map('Pack box', 2, [{ id: 'b', type: 'Activity', name: 'New' }]))).toBe(false)
    expect(overwrites([{ op: 'add_node', node: { id: 'c' } }], map('Pack', 2), map('Pack', 5))).toBe(false)
  })
  it('does not when they changed the same thing, or it is gone', () => {
    expect(overwrites(time, map('Pack', 2), map('Pack', 5))).toBe(true)
    expect(overwrites(time, map('Pack', 2), { graph: { nodes: [], edges: [] } as unknown as ModelGraph, scope: null })).toBe(true)
    expect(overwrites([{ op: 'remove_node', id: 'a' }], map('Pack', 2), map('Pack', 5))).toBe(true)
    expect(overwrites([{ op: 'set_scope', scope: {} } as unknown as Operation], map('Pack', 2), { ...map('Pack', 2), scope: { a: 1 } })).toBe(true)
  })
})
