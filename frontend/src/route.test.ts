import { describe, expect, it } from 'vitest'

import { hits, routeAll, shared, type Box, type Line, type Point, type Route } from './route'

const step = (id: string, x: number, y: number, h = 146): Box => ({ id, type: 'Activity', x, y, w: 180, h, within: [] })
const work = (source: string, target: string, label: string[] = []): Line =>
  ({ id: `${source}-${target}`, source, target, kind: 'work', main: true, label, gap: 6 })
const segments = (r: Route): [Point, Point][] => r.points.slice(1).map((p, i) => [r.points[i], p])

function throughBoxes(boxes: Box[], lines: Line[], routes: Map<string, Route>): string[] {
  return lines.flatMap((l) => boxes
    .filter((b) => b.id !== l.source && b.id !== l.target && segments(routes.get(l.id)!).some((s) => hits(s, b, 0)))
    .map((b) => `${l.id} behind ${b.id}`))
}

describe('AC-H12: arrows a person can follow', () => {
  // The shape of the example map: a branch into two rows that both end at the customer.
  const boxes: Box[] = [
    step('a', 240, 250), step('b', 540, 250, 190), step('c', 840, 250), step('d', 840, 442), step('e', 1140, 250), step('f', 1140, 442),
    { id: 'customer', type: 'Customer', x: 700, y: 0, w: 140, h: 95, within: [] },
    { id: 'system', type: 'InformationSystem', x: 715, y: 124, w: 110, h: 50, within: [] },
    { id: 'inspector', type: 'ExternalParty', x: 860, y: 620, w: 140, h: 60, within: [] },
  ]
  const info = (source: string, target: string): Line => ({ id: `${source}-${target}`, source, target, kind: 'info', main: false, label: [], gap: 6 })
  const out = (source: string): Line => ({ ...work(source, 'customer'), main: false })
  const lines = [work('a', 'b', ['wait 3 h']), work('b', 'c', ['wait 3 h', '35%']), work('b', 'd', ['wait 1 h', '65%']), work('c', 'e'), work('d', 'f'),
    out('e'), out('f'), info('customer', 'system'), info('system', 'a'), info('system', 'c'), info('d', 'inspector'), info('inspector', 'd')]
  const routes = routeAll(boxes, lines)

  it('gives every arrow a way that never passes behind a box', () => {
    expect(routes.size).toBe(lines.length)
    expect(throughBoxes(boxes, lines, routes)).toEqual([])
  })

  it('never lays unrelated arrows on top of each other', () => {
    const clash: string[] = []
    for (const p of lines) {
      for (const q of lines) {
        if (p.id >= q.id || (p.kind === q.kind && (p.source === q.source || p.target === q.target))) continue
        for (const s of segments(routes.get(p.id)!)) for (const t of segments(routes.get(q.id)!)) if (shared(s, t) > 3) clash.push(`${p.id} on ${q.id}`)
      }
    }
    expect(clash).toEqual([])
  })

  it('draws a straight arrow between neighbours, also when one was dragged a little', () => {
    expect(routes.get('a-b')!.points).toHaveLength(2)
    const moved = [step('a', 0, 0), step('b', 300, 23)]
    const r = routeAll(moved, [work('a', 'b')]).get('a-b')!
    expect(r.points).toHaveLength(2)
    expect(r.points[0].y).toBe(r.points[1].y)
  })

  it('keeps labels clear of boxes and of each other', () => {
    const labelled = lines.filter((l) => l.label.length)
    const spots = labelled.map((l) => routes.get(l.id)!.label!)
    for (const p of spots) for (const b of boxes) expect(hits([p, { x: p.x + 50, y: p.y + 15 }], b, 0)).toBe(false)
    expect(new Set(spots.map((p) => `${Math.round(p.x)},${Math.round(p.y)}`)).size).toBe(spots.length)
  })

  it('is quick enough to follow a box while it is dragged', () => {
    const many = Array.from({ length: 200 }, (_, i) => step(`n${i}`, (i % 40) * 300, Math.floor(i / 40) * 220))
    const joined = many.slice(1).map((b, i) => work(many[i].id, b.id))
    // The best of a few: how fast it is, not how busy the computer is at the moment.
    const small = Math.min(...Array.from({ length: 8 }, () => {
      const start = performance.now()
      routeAll(boxes, lines)
      return performance.now() - start
    }))
    const again = performance.now()
    expect(routeAll(many, joined).size).toBe(199)
    console.log(`routes: ${small.toFixed(0)} ms for the small map, ${(performance.now() - again).toFixed(0)} ms for 200 steps`)
    expect(small).toBeLessThan(50)
  })
})
