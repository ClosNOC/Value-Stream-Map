// Where things go in the Overview picture. Drawing only: columns, rows and sizes come from the server.

import type { OverviewLevel } from './api'

export const CELL = { least: 132, most: 200, lane: 206, centre: 58, big: 96, small: 34 }

export interface Spot { x: number; y: number; r: number }
export interface Plan {
  cell: number
  height: number
  spots: Map<string, Spot>
  lines: { id: string; path: string; main: boolean }[]
}

export const START = '__start', END = '__end'
export const radius = (size: number) => Math.max(CELL.small, CELL.big * Math.sqrt(size / 100)) / 2

/** Everything within the width given: a long map goes on in the next band, like lines of text. */
export function planOverview(level: OverviewLevel, width: number, ends: boolean): Plan {
  const extra = ends ? 1 : 0
  const columns = level.columns + 2 * extra
  const perBand = Math.max(1, Math.min(columns, Math.floor(width / CELL.least)))
  const cell = Math.min(CELL.most, width / perBand)
  const lanes: number[] = []
  const place = (column: number, row: number) => {
    const band = Math.floor(column / perBand)
    lanes[band] = Math.max(lanes[band] ?? 1, row + 1)
    return { band, at: column % perBand, row }
  }
  const cells = new Map(level.steps.map((s) => [s.activity_id, { ...place(s.column + extra, s.row), r: radius(s.size) }]))
  if (ends) {
    cells.set(START, { ...place(0, 0), r: 27 })
    cells.set(END, { ...place(columns - 1, 0), r: 27 })
  }
  const tops: number[] = []
  let height = 0
  for (let b = 0; b < lanes.length; b++) { tops[b] = height; height += (lanes[b] ?? 1) * CELL.lane + 16 }
  const spots = new Map([...cells].map(([id, c]) => [id, { x: (c.at + 0.5) * cell, y: tops[c.band] + c.row * CELL.lane + CELL.centre, r: c.r }]))

  const links: [string, string][] = [...level.links]
  if (ends) {
    const to = new Set(level.links.map((l) => l[1])), from = new Set(level.links.map((l) => l[0]))
    for (const s of level.steps) {
      if (!to.has(s.activity_id)) links.push([START, s.activity_id])
      if (!from.has(s.activity_id)) links.push([s.activity_id, END])
    }
  }
  const main = new Set([START, END, ...level.steps.filter((s) => s.main).map((s) => s.activity_id)])
  const lines = links.flatMap(([a, b]) => {
    const p = spots.get(a), q = spots.get(b), ca = cells.get(a), cb = cells.get(b)
    if (!p || !q || !ca || !cb) return []
    const x1 = p.x + p.r + 3, x2 = q.x - q.r - 9
    let path: string
    if (ca.band === cb.band && cb.at === ca.at + 1) {
      const mid = (ca.at + 1) * cell
      path = p.y === q.y ? `M${x1} ${p.y}H${x2}` : bend([[x1, p.y], [mid, p.y], [mid, q.y], [x2, q.y]])
    } else {
      // Round the outside: along the foot of the lane, clear of circles and names.
      const foot = p.y - CELL.centre + CELL.lane + (ca.band === cb.band ? -2 : 8 + (lanes[ca.band] - 1 - ca.row) * CELL.lane)
      const out = Math.min((ca.at + 1) * cell, width - 4), back = Math.max(cb.at * cell, 4)
      path = bend([[x1, p.y], [out, p.y], [out, foot], [back, foot], [back, q.y], [x2, q.y]])
    }
    return [{ id: `${a}>${b}`, path, main: main.has(a) && main.has(b) }]
  })
  return { cell, height, spots, lines }
}

function bend(points: [number, number][]): string {
  let d = `M${points[0][0]} ${points[0][1]}`
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1], points[i], points[i + 1]]
    const near = (p: [number, number]) => {
      const long = Math.hypot(p[0] - b[0], p[1] - b[1])
      const cut = Math.min(12, long / 2)
      return long ? [b[0] + (p[0] - b[0]) / long * cut, b[1] + (p[1] - b[1]) / long * cut] : b
    }
    const s = near(a), e = near(c)
    d += `L${s[0]} ${s[1]}Q${b[0]} ${b[1]} ${e[0]} ${e[1]}`
  }
  const last = points[points.length - 1]
  return `${d}L${last[0]} ${last[1]}`
}
