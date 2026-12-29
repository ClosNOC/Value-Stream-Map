import { describe, expect, it } from 'vitest'

import { layers } from './layout'

describe('layers (presentation only)', () => {
  it('puts a serial flow in one column per activity', () => {
    expect(layers(['a', 'b', 'c'], [{ source: 'a', target: 'b' }, { source: 'b', target: 'c' }]))
      .toEqual([['a'], ['b'], ['c']])
  })
  it('puts parallel branches in the same column', () => {
    const edges = [['a', 'b'], ['a', 'c'], ['b', 'd'], ['c', 'd']].map(([source, target]) => ({ source, target }))
    expect(layers(['a', 'b', 'c', 'd'], edges)).toEqual([['a'], ['b', 'c'], ['d']])
  })
  it('falls back to input order on a cycle', () => {
    expect(layers(['a', 'b'], [{ source: 'a', target: 'b' }, { source: 'b', target: 'a' }])).toEqual([['a'], ['b']])
  })
})
