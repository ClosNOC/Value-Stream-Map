import { describe, expect, it } from 'vitest'

import type { OverviewLevel, OverviewStep } from './api'
import { planOverview } from './plan'

const step = (id: string, column: number, row = 0, size = 50): OverviewStep => ({
  activity_id: id, name: id, kind: 'Work', time: '1 hour', size, column, row, state: 'open', stays: null, why: null, main: row === 0, best: false, inside: 0, adds: null })
const level = (steps: OverviewStep[], links: [string, string][], columns: number): OverviewLevel =>
  ({ steps, links, columns, looped: false, missing: 0, total: '1 hour', gap: null, whole: null })

describe('AC-H18: the whole map fits the width', () => {
  it.each([400, 1000, 1300, 1900])('60 steps in %i px', (width) => {
    const steps = Array.from({ length: 60 }, (_, i) => step(`s${i}`, i, 0, i % 2 ? 100 : 0))
    const plan = planOverview(level(steps, steps.slice(1).map((s, i) => [`s${i}`, s.activity_id]), 60), width, true)
    const spots = [...plan.spots.values()]
    for (const s of spots) {
      expect(s.x - plan.cell / 2).toBeGreaterThanOrEqual(-0.01)
      expect(s.x + plan.cell / 2).toBeLessThanOrEqual(width + 0.01)
      expect(s.y).toBeLessThan(plan.height)
    }
    expect(new Set(spots.map((s) => `${s.x},${s.y}`)).size).toBe(62)
    expect(plan.lines).toHaveLength(61)
  })
  it('draws branches, and an empty map', () => {
    const plan = planOverview(level([step('a', 0), step('b', 1), step('c', 1, 1), step('d', 2)], [['a', 'b'], ['a', 'c'], ['b', 'd'], ['c', 'd'], ['a', 'd']], 3), 1200, true)
    expect(plan.lines).toHaveLength(7)
    expect(planOverview(level([], [], 0), 1200, true).spots.size).toBe(2)
  })
})
