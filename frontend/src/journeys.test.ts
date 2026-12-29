import { describe, expect, it } from 'vitest'

import type { CompanyStream, CompanyView, ModelSummary } from './api'
import { journeys } from './journeys'

const stream = (id: string, title: string, kind = 'CustomerFacing') => ({ model_id: id, name: `map ${id}`, title, kind }) as CompanyStream
const model = (id: string, improves?: string) => ({ id, improves: improves ? { name: '', model_id: improves, version_id: null } : null }) as ModelSummary
const link = (from: string, to: string) => ({ id: from + to, from_model_id: from, to_model_id: to, kind: 'Triggers', description: '' }) as CompanyView['links'][number]

describe('AC-H20: home shows what a company does, in the order it happens', () => {
  it('puts versions together and follows the links', () => {
    const { main, support } = journeys([stream('c', 'Goods'), stream('b', 'Goods'), stream('a', 'Goods'), stream('o', 'Take orders'), stream('r', 'Rates', 'ValueEnabling')],
      [model('a'), model('b', 'a'), model('c', 'b'), model('o'), model('r')], [link('o', 'a'), link('r', 'o')])
    expect(main.map((j) => j.title)).toEqual(['Take orders', 'Goods'])
    expect(main[1].maps.map((m) => m.model_id)).toEqual(['a', 'b', 'c'])
    expect(support.map((j) => j.title)).toEqual(['Rates'])
  })
  it('tells two of the same name apart, and survives circles', () => {
    const { main } = journeys([stream('a', 'Goods'), stream('b', 'Goods')], [model('a'), model('b')], [link('a', 'b'), link('b', 'a')])
    expect(main.map((j) => j.title)).toEqual(['map a', 'map b'])
    expect(journeys([stream('a', 'Goods'), stream('b', 'Goods')], [model('a', 'b'), model('b', 'a')], []).main.flatMap((j) => j.maps)).toHaveLength(2)
  })
})
