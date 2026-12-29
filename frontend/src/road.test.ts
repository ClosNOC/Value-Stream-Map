import { describe, expect, it } from 'vitest'

import { pictureFor } from './Pictures'
import { ROAD, placeStops } from './road'

describe('AC-H17: the journey fits on a slide', () => {
  it.each([[[100]], [[11, 45, 2, 6, 14, 22]], [[57, 0.02, 18, 8, 0.0001, 14, 0.0001, 2, 0.0002, 0.3, 0.02, 0.7]], [Array(17).fill(5.9)], [[0, 100, 0]]])('%j', (shares) => {
    const stops = placeStops(shares)
    stops.forEach((s, i) => {
      expect(s.x - s.size / 2).toBeGreaterThanOrEqual(ROAD.ends - 1)
      expect(s.x + s.size / 2).toBeLessThanOrEqual(ROAD.width - ROAD.ends + 1)
      expect(s.label).toBeGreaterThan(60)
      const next = stops[i + 1], same = stops[i + 2]
      if (next) expect(next.x - s.x).toBeGreaterThan((next.size + s.size) / 2)
      if (same) expect(same.x - s.x).toBeGreaterThan((same.label + s.label) / 2)
    })
  })
  it('keeps areas in proportion, and says which circles are not', () => {
    const [a, b, c] = placeStops([80, 20, 0.01])
    expect((a.size / b.size) ** 2).toBeCloseTo(4)
    expect([a, b, c].map((s) => s.drawnLarger)).toEqual([false, false, true])
  })
  it('finds a picture, and has one for any other name', () => {
    expect(pictureFor('Cool product', 'Work')).toBe('cold')
    expect(pictureFor('Anything', 'Transport')).toBe('truck')
    expect(pictureFor('Enter the unknown thing', 'Work')).toBe('paper')
    expect(pictureFor('Xyz', 'Work')).toBe('work')
  })
})
