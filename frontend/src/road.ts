// Where the stops of the journey go on a slide. Drawing only: the shares come from the server.

export const ROAD = { width: 1200, ends: 118, biggest: 250, smallest: 42, slot: 66, gap: 10 }

export interface Place { x: number; size: number; label: number; above: boolean; drawnLarger: boolean }

/** Circles whose areas follow the shares, as big as fits. Very small ones are drawn larger, to be seen. */
export function placeStops(shares: number[]): Place[] {
  const room = ROAD.width - 2 * ROAD.ends
  // Every stop keeps a stretch of road wide enough for its label, however small its circle.
  const slot = Math.min(ROAD.slot, room / Math.max(1, shares.length))
  const least = Math.min(ROAD.smallest, slot - 4)
  const stretch = (size: number) => Math.max(slot, size + 4)
  const at = (top: number) => {
    const largest = Math.max(...shares, 1e-9)
    return shares.map((s) => Math.max(least, top * Math.sqrt(s / largest)))
  }
  const long = (sizes: number[]) => { let sum = 0; for (const s of sizes) sum += stretch(s); return sum }
  let top = ROAD.biggest
  while (top > least && long(at(top)) > room) top -= 2
  const sizes = at(top)
  const gap = (room - long(sizes)) / Math.max(1, shares.length)
  let x = ROAD.ends
  const centres = sizes.map((s) => { const c = x + (stretch(s) + gap) / 2; x += stretch(s) + gap; return c })
  const exact = shares.map((s) => top * Math.sqrt(s / Math.max(...shares, 1e-9)))
  return centres.map((c, i) => {
    // Labels take turns above and below, so each has the room of its neighbour too.
    const left = i >= 2 ? c - centres[i - 2] : 2 * c
    const right = i + 2 < centres.length ? centres[i + 2] - c : 2 * (ROAD.width - c)
    return { x: c, size: sizes[i], above: i % 2 === 0, drawnLarger: exact[i] < sizes[i] - 0.5,
      label: Math.min(220, Math.min(left, right) - ROAD.gap) }
  })
}
