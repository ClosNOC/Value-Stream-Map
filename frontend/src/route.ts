// Finds a path for every arrow on the map. Only drawing: positions on the screen, no figures.
//
// The rules, in order of weight: an arrow never passes behind a box; two arrows share a stretch
// only when they fork from, or join at, the same place; crossings, turns and length are kept
// low. A handful of simple right-angled shapes is tried for each arrow and the best is kept.

export interface Point { x: number; y: number }
export interface Rect { x: number; y: number; w: number; h: number }
export type Side = 'left' | 'right' | 'top' | 'bottom'

export interface Box extends Rect {
  id: string
  type: string
  /** Boxes this one is drawn inside of. */
  within: string[]
  /** Room above the box that is taken by a label. */
  above?: number
}
export interface Line {
  id: string
  source: string
  target: string
  /** Arrows of one kind may fork from, or join at, one point. */
  kind: string
  /** Work moving on from one step to the next. */
  main: boolean
  label: string[]
  /** Free space to keep between the line and its label. */
  gap: number
}
export interface Route {
  points: Point[]
  /** Where a button on the line goes. */
  at: Point
  /** Top left corner of the label. */
  label: Point | null
  /** Short stretches where this arrow passes over an unrelated one, which is interrupted there. */
  over: [Point, Point][]
}

const OUT: Record<Side, Point> = { left: { x: -1, y: 0 }, right: { x: 1, y: 0 }, top: { x: 0, y: -1 }, bottom: { x: 0, y: 1 } }
const SIDES: Side[] = ['right', 'left', 'bottom', 'top']
const LEAVE = [18, 32]
/** An arrow runs straight for a little before it arrives, so that its head stands clear. */
const ARRIVE = [30, 44, 16]
const BLOCKED = 5000

type Segment = [Point, Point]
interface Drawn { line: Line; segments: Segment[] }

const segmentsOf = (points: Point[]): Segment[] => points.slice(1).map((p, i) => [points[i], p])
const flat = ([a, b]: Segment) => Math.abs(a.y - b.y) < 0.5
const lengthOf = ([a, b]: Segment) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y)
const between = (v: number, a: number, b: number) => v > Math.min(a, b) && v < Math.max(a, b)
const overlap = (a1: number, a2: number, b1: number, b2: number) =>
  Math.min(Math.max(a1, a2), Math.max(b1, b2)) - Math.max(Math.min(a1, a2), Math.min(b1, b2))

export function hits([a, b]: Segment, r: Rect, room: number): boolean {
  return Math.max(a.x, b.x) > r.x - room && Math.min(a.x, b.x) < r.x + r.w + room
    && Math.max(a.y, b.y) > r.y - room && Math.min(a.y, b.y) < r.y + r.h + room
}

/** How far two parallel stretches run on top of each other; 0 when they do not. */
export function shared(p: Segment, q: Segment): number {
  if (flat(p) !== flat(q)) return 0
  const away = flat(p) ? Math.abs(p[0].y - q[0].y) : Math.abs(p[0].x - q[0].x)
  if (away > 7) return 0
  return Math.max(0, flat(p) ? overlap(p[0].x, p[1].x, q[0].x, q[1].x) : overlap(p[0].y, p[1].y, q[0].y, q[1].y))
}

function crosses(p: Segment, q: Segment): boolean {
  if (flat(p) === flat(q)) return false
  const [h, v] = flat(p) ? [p, q] : [q, p]
  return between(v[0].x, h[0].x, h[1].x) && between(h[0].y, v[0].y, v[1].y)
}

const together = (a: Line, b: Line) => a.kind === b.kind && (a.source === b.source || a.target === b.target)

/** Drops repeated points and points on a straight line. Null when the path doubles back. */
function tidy(points: Point[]): Point[] | null {
  const out: Point[] = []
  for (const p of points) {
    const last = out[out.length - 1]
    if (last && Math.abs(last.x - p.x) < 0.5 && Math.abs(last.y - p.y) < 0.5) continue
    const before = out[out.length - 2]
    if (last && before) {
      const sameX = Math.abs(before.x - last.x) < 0.5 && Math.abs(last.x - p.x) < 0.5
      const sameY = Math.abs(before.y - last.y) < 0.5 && Math.abs(last.y - p.y) < 0.5
      if (sameX || sameY) {
        const forward = sameX ? (last.y - before.y) * (p.y - last.y) : (last.x - before.x) * (p.x - last.x)
        if (forward < 0) return null
        out.pop()
      }
    }
    out.push(p)
  }
  return out
}

/** The usual place for an arrow to touch a side: level with the figures, or the middle. */
function anchor(b: Box, side: Side): Point {
  if (side === 'top' || side === 'bottom') return { x: b.x + b.w * (side === 'top' && b.above ? 0.8 : 0.5), y: side === 'top' ? b.y : b.y + b.h }
  const y = b.type === 'Activity' && b.h > 90 ? 60 : b.type === 'Customer' || b.type === 'ExternalParty' ? b.h * 0.65 : b.h / 2
  return { x: side === 'left' ? b.x : b.x + b.w, y: b.y + y }
}

export function routeAll(boxes: Box[], lines: Line[]): Map<string, Route> {
  const byId = new Map(boxes.map((b) => [b.id, b]))
  const known = lines.filter((l) => byId.has(l.source) && byId.has(l.target) && l.source !== l.target)
  const obstacles = boxes.map((b) => ({ box: b, rect: { x: b.x, y: b.y - (b.above ?? 0), w: b.w, h: b.h + (b.above ?? 0) } }))
  const distance = (l: Line) => {
    const a = byId.get(l.source)!, b = byId.get(l.target)!
    return Math.abs(a.x + a.w / 2 - b.x - b.w / 2) + Math.abs(a.y + a.h / 2 - b.y - b.h / 2)
  }
  const order = [...known].sort((p, q) => Number(q.main) - Number(p.main) || distance(p) - distance(q))

  const best = (line: Line, sidesA: Side[], sidesB: Side[], port: (end: 'source' | 'target', side: Side, other: Side) => Point, drawn: Drawn[], choosing: boolean) => {
    const a = byId.get(line.source)!, b = byId.get(line.target)!
    const reach = boxes.length > 60 ? 160 : Infinity
    const zone: Rect = { x: Math.min(a.x, b.x) - reach, y: Math.min(a.y, b.y) - reach, w: Math.abs(a.x - b.x) + 200 + 2 * reach, h: Math.abs(a.y - b.y) + 200 + 2 * reach }
    // A box around both ends is the room they are in, not something in the way.
    const inWay = obstacles.filter(({ box, rect }) => box !== a && box !== b && !a.within.includes(box.id) && !b.within.includes(box.id)
      && !box.within.includes(a.id) && !box.within.includes(b.id) && (reach === Infinity || hits([{ x: rect.x, y: rect.y }, { x: rect.x + rect.w, y: rect.y + rect.h }], zone, 0)))
    const lanesX = new Set<number>(), lanesY = new Set<number>()
    for (const { rect: r } of [...inWay, { rect: a }, { rect: b }]) {
      for (const d of [18, 32, 44]) { lanesX.add(r.x - d); lanesX.add(r.x + r.w + d) }
      for (const d of [18, 32, 46]) { lanesY.add(r.y - d); lanesY.add(r.y + r.h + d) }
    }
    const others = drawn.map((d) => ({ segments: d.segments, together: together(d.line, line),
      // Arrows at the same box get their own place on its side later, so touching there is no clash yet.
      meet: choosing && [d.line.source, d.line.target].some((id) => id === line.source || id === line.target) }))
    let found: { points: Point[]; cost: number; sides: [Side, Side] } | null = null

    const consider = (raw: Point[], sa: Side, sb: Side, extra: number) => {
      const points = tidy(raw)
      if (!points || points.length < 2) return
      const segments = segmentsOf(points)
      let cost = extra + (segments.length - 1) * 70
      for (const s of segments) cost += lengthOf(s)
      if (found && cost >= found.cost) return
      segments.forEach((s, i) => {
        for (const { rect } of inWay) if (hits(s, rect, 7)) cost += BLOCKED
        if (i > 0 && hits(s, a, 5)) cost += BLOCKED
        if (i < segments.length - 1 && hits(s, b, 5)) cost += BLOCKED
      })
      if (found && cost >= found.cost) return
      for (const o of others) {
        for (const q of o.segments) {
          for (const s of segments) {
            const along = shared(s, q)
            if (along > 3) cost += o.together ? -0.1 * along : o.meet ? 40 : 400 + 3 * along
            else if (!o.together && crosses(s, q)) cost += 240
          }
        }
      }
      if (!found || cost < found.cost) found = { points, cost, sides: [sa, sb] }
    }

    for (const sa of sidesA) {
      for (const sb of sidesB) {
        const p = port('source', sa, sb), q = port('target', sb, sa)
        // The saw-tooth roof of a customer or supplier is a poor place for an arrow.
        const roof = (box: Box, side: Side) => side !== 'top' ? 0 : box.type === 'Customer' ? 260 : box.type === 'ExternalParty' ? 90 : 0
        const extra = roof(a, sa) + roof(b, sb)
        if (OUT[sa].x + OUT[sb].x === 0 && OUT[sa].y + OUT[sb].y === 0) {
          const ahead = (q.x - p.x) * OUT[sa].x + (q.y - p.y) * OUT[sa].y
          const level = OUT[sa].x !== 0 ? Math.abs(p.y - q.y) < 0.5 : Math.abs(p.x - q.x) < 0.5
          if (ahead > 0 && level) consider([p, q], sa, sb, extra)
          // While sides are being chosen, count on the ports being made level later.
          else if (ahead > 0 && choosing) {
            const [lo, hi] = OUT[sa].x !== 0 ? [Math.max(a.y, b.y) + 10, Math.min(a.y + a.h, b.y + b.h) - 10] : [Math.max(a.x, b.x) + 10, Math.min(a.x + a.w, b.x + b.w) - 10]
            if (hi > lo) {
              const mid = (lo + hi) / 2
              consider(OUT[sa].x !== 0 ? [{ x: p.x, y: mid }, { x: q.x, y: mid }] : [{ x: mid, y: p.y }, { x: mid, y: q.y }], sa, sb, extra + 5)
            }
          }
        }
        for (const da of LEAVE) {
          for (const db of ARRIVE) {
            const s = { x: p.x + OUT[sa].x * da, y: p.y + OUT[sa].y * da }
            const t = { x: q.x + OUT[sb].x * db, y: q.y + OUT[sb].y * db }
            const nudge = extra + (da + db) / 50 + (db === 16 ? 45 : 0)
            consider([p, s, { x: t.x, y: s.y }, t, q], sa, sb, nudge)
            consider([p, s, { x: s.x, y: t.y }, t, q], sa, sb, nudge)
            // A detour that is longer than the best way so far costs more, whatever else it does.
            const reach = (d: number) => !found || nudge + d < found.cost
            const stubs = da + db, dx = Math.abs(s.x - t.x), dy = Math.abs(s.y - t.y)
            for (const x of [(s.x + t.x) / 2, ...lanesX]) if (reach(stubs + dy + Math.abs(s.x - x) + Math.abs(t.x - x))) consider([p, s, { x, y: s.y }, { x, y: t.y }, t, q], sa, sb, nudge)
            for (const y of [(s.y + t.y) / 2, ...lanesY]) if (reach(stubs + dx + Math.abs(s.y - y) + Math.abs(t.y - y))) consider([p, s, { x: s.x, y }, { x: t.x, y }, t, q], sa, sb, nudge)
          }
        }
      }
    }
    return found as { points: Point[]; cost: number; sides: [Side, Side] } | null
  }

  // First pass: which sides each arrow uses. Work moving on always leaves right and arrives left.
  const sides = new Map<string, [Side, Side]>()
  let drawn: Drawn[] = []
  for (const line of order) {
    const a = byId.get(line.source)!, b = byId.get(line.target)!
    const onward = line.main && b.x > a.x + a.w + 36
    const got = best(line, onward ? ['right'] : SIDES, onward ? ['left'] : SIDES,
      (end, side) => anchor(end === 'source' ? a : b, side), drawn, true)
    if (!got) continue
    sides.set(line.id, got.sides)
    drawn.push({ line, segments: segmentsOf(got.points) })
  }

  // Arrows that share a side get their own place on it, in the order of where they lead.
  const ports = new Map<string, Point>()
  const ends = new Map<string, { key: string; main: boolean; toward: number; ids: string[] }[]>()
  for (const line of order) {
    const chosen = sides.get(line.id)
    if (!chosen) continue
    for (const end of ['source', 'target'] as const) {
      const side = chosen[end === 'source' ? 0 : 1]
      const other = byId.get(end === 'source' ? line.target : line.source)!
      const at = `${line[end]}|${side}`
      const list = ends.get(at) ?? []
      ends.set(at, list)
      const key = `${end}|${line.kind}`
      // By direction, not by place: the arrow that goes further leaves on the outside, so they do not cross.
      const box = byId.get(line[end])!
      const dx = other.x + other.w / 2 - box.x - box.w / 2, dy = other.y + other.h / 2 - box.y - box.h / 2
      const toward = side === 'left' || side === 'right' ? dy / Math.max(Math.abs(dx), 1) : dx / Math.max(Math.abs(dy), 1)
      const same = list.find((g) => g.key === key)
      if (same) same.ids.push(`${line.id}|${end}`)
      else list.push({ key, main: line.main, toward, ids: [`${line.id}|${end}`] })
    }
  }
  for (const [at, groups] of ends) {
    const cut = at.lastIndexOf('|')
    const box = byId.get(at.slice(0, cut))!
    const side = at.slice(cut + 1) as Side
    const usual = anchor(box, side)
    groups.sort((p, q) => Number(q.main) - Number(p.main) || p.toward - q.toward)
    if (side === 'top' || side === 'bottom') groups.sort((p, q) => p.toward - q.toward)
    groups.forEach((g, i) => {
      const point = groups.length === 1 ? usual
        : (side === 'left' || side === 'right') && box.type !== 'Activity' ? { x: usual.x, y: box.y + box.h * (0.42 + (0.36 * i) / (groups.length - 1)) }
        : side === 'left' || side === 'right' ? { x: usual.x, y: Math.min(usual.y + i * 24, box.y + box.h - 10) }
          : { x: box.x + (box.w * (i + 1)) / (groups.length + 1), y: usual.y }
      for (const id of g.ids) ports.set(id, point)
    })
  }
  // Facing sides that nearly line up are made level, so the arrow is straight.
  for (const line of order) {
    const chosen = sides.get(line.id)
    if (!chosen) continue
    const a = byId.get(line.source)!, b = byId.get(line.target)!
    const p = ports.get(`${line.id}|source`)!, q = ports.get(`${line.id}|target`)!
    const alone = (end: 'source' | 'target') => ends.get(`${line[end]}|${chosen[end === 'source' ? 0 : 1]}`)!.length === 1
    if (OUT[chosen[0]].x !== 0 && OUT[chosen[1]].x === -OUT[chosen[0]].x) {
      if (p.y > b.y + 10 && p.y < b.y + b.h - 10 && (line.main || alone('target'))) ports.set(`${line.id}|target`, { x: q.x, y: p.y })
      else if (q.y > a.y + 10 && q.y < a.y + a.h - 10 && alone('source')) ports.set(`${line.id}|source`, { x: p.x, y: q.y })
    } else if (OUT[chosen[0]].y !== 0 && OUT[chosen[1]].y === -OUT[chosen[0]].y) {
      if (p.x > b.x + 10 && p.x < b.x + b.w - 10) ports.set(`${line.id}|target`, { x: p.x, y: q.y })
      else if (q.x > a.x + 10 && q.x < a.x + a.w - 10) ports.set(`${line.id}|source`, { x: q.x, y: p.y })
    }
  }

  drawn = []
  const paths = new Map<string, Point[]>()
  for (const line of order) {
    const chosen = sides.get(line.id)
    if (!chosen) continue
    const got = best(line, [chosen[0]], [chosen[1]], (end) => ports.get(`${line.id}|${end}`)!, drawn, false)
      ?? best(line, SIDES, SIDES, (end, side) => anchor(byId.get(line[end])!, side), drawn, false)
    if (!got) continue
    paths.set(line.id, got.points)
    drawn.push({ line, segments: segmentsOf(got.points) })
  }

  // Labels last, where neither a box, another label nor another arrow is in the way.
  const labels: Rect[] = []
  const rank = new Map(lines.map((l, i) => [l.id, i]))
  const out = new Map<string, Route>()
  for (const { line, segments } of drawn) {
    const others = drawn.filter((d) => d.line !== line)
    const w = line.label.length ? Math.min(118, 12 + 6.9 * Math.max(...line.label.map((t) => t.length))) : 0
    const h = 15 * line.label.length + 3
    let top: { cost: number; at: Point; label: Rect } | null = null
    for (const s of segments) {
      const long = lengthOf(s)
      const mine = others.every((o) => o.segments.every((q) => shared(s, q) < long * 0.5))
      for (const part of [0.5, 0.35, 0.65, 0.2, 0.8]) {
        const at = { x: s[0].x + (s[1].x - s[0].x) * part, y: s[0].y + (s[1].y - s[0].y) * part }
        const spots: Rect[] = flat(s)
          ? [{ x: at.x - w / 2, y: at.y - h - line.gap, w, h }, { x: at.x - w / 2, y: at.y + line.gap, w, h }]
          : [{ x: at.x + line.gap, y: at.y - h / 2, w, h }, { x: at.x - w - line.gap, y: at.y - h / 2, w, h }]
        spots.forEach((label, i) => {
          let cost = i * 12 + Math.abs(part - 0.5) * 60 - Math.min(long, 160) * 0.5 + (mine ? 0 : 250) + (flat(s) ? 0 : 25)
          const corner: Segment = [{ x: label.x, y: label.y }, { x: label.x + label.w, y: label.y + label.h }]
          for (const { box, rect } of obstacles) if (box.type !== 'Group' && hits(corner, rect, 1)) cost += 1000
          for (const r of labels) if (hits(corner, r, 2)) cost += 1000
          for (const o of others) for (const q of o.segments) if (hits(q, label, 1)) cost += 300
          for (const q of segments) if (q !== s && hits(q, label, 0)) cost += 200
          if (!top || cost < top.cost) top = { cost, at, label }
        })
      }
    }
    const spot = top as { cost: number; at: Point; label: Rect } | null
    if (!spot) continue
    if (line.label.length) labels.push(spot.label)
    const over: Segment[] = []
    for (const o of others) {
      // The arrow drawn later is the one on top.
      if (together(o.line, line) || rank.get(o.line.id)! > rank.get(line.id)!) continue
      for (const s of segments) for (const q of o.segments) {
        if (!crosses(s, q)) continue
        const p = flat(s) ? { x: q[0].x, y: s[0].y } : { x: s[0].x, y: q[0].y }
        over.push(flat(s) ? [{ x: p.x - 5, y: p.y }, { x: p.x + 5, y: p.y }] : [{ x: p.x, y: p.y - 5 }, { x: p.x, y: p.y + 5 }])
      }
    }
    out.set(line.id, { over, points: paths.get(line.id)!, at: spot.at, label: line.label.length ? { x: spot.label.x, y: spot.label.y } : null })
  }
  return out
}

/** The arrowhead as its own slim shape, and the line cut short so that it ends inside the head. */
export function arrowOf(points: Point[], long: number, half: number): { line: Point[]; head: string } {
  const [from, end] = points.slice(-2)
  const d = { x: Math.sign(end.x - from.x), y: Math.sign(end.y - from.y) }
  // Along the arrow, and to its side, measured back from the tip.
  const at = (back: number, side: number) => `${end.x - d.x * back - d.y * side},${end.y - d.y * back + d.x * side}`
  const inside = Math.min(long * 0.75, lengthOf([from, end]))
  return {
    line: [...points.slice(0, -1), { x: end.x - d.x * inside, y: end.y - d.y * inside }],
    head: `M${at(1, 0)}L${at(long, half)}L${at(long * 0.78, 0)}L${at(long, -half)}Z`,
  }
}

/** The path as SVG, with rounded corners. */
export function pathOf(points: Point[], radius = 12): string {
  const parts = [`M${points[0].x},${points[0].y}`]
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1], points[i], points[i + 1]]
    const r = Math.min(radius, lengthOf([a, b]) / 2, lengthOf([b, c]) / 2)
    const to = (p: Point) => ({ x: b.x + Math.sign(p.x - b.x) * r, y: b.y + Math.sign(p.y - b.y) * r })
    const [s, e] = [to(a), to(c)]
    parts.push(`L${s.x},${s.y}Q${b.x},${b.y} ${e.x},${e.y}`)
  }
  const end = points[points.length - 1]
  return `${parts.join('')}L${end.x},${end.y}`
}
