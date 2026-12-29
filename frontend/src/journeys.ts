// Puts a company's maps in the order the work happens. Arrangement only.

import type { CompanyStream, CompanyView, ModelSummary } from './api'
import { layers } from './layout'

export interface Journey {
  id: string
  title: string
  kind: CompanyStream['kind']
  /** Today's map first, then what improves it. */
  maps: CompanyStream[]
}

export function journeys(streams: CompanyStream[], models: ModelSummary[], links: CompanyView['links']): { main: Journey[]; support: Journey[]; owner: Map<string, string> } {
  const here = new Map(streams.map((s) => [s.model_id, s]))
  const improves = new Map(models.flatMap((m) => m.improves?.model_id && here.has(m.improves.model_id) && m.id !== m.improves.model_id ? [[m.id, m.improves.model_id] as const] : []))
  const owner = new Map<string, string>()
  const depth = new Map<string, number>()
  for (const s of streams) {
    let id = s.model_id, steps = 0
    const seen = new Set([id])
    while (improves.has(id) && !seen.has(improves.get(id)!)) { id = improves.get(id)!; seen.add(id); steps++ }
    owner.set(s.model_id, id)
    depth.set(s.model_id, steps)
  }
  const groups = new Map<string, CompanyStream[]>()
  for (const s of streams) groups.set(owner.get(s.model_id)!, [...(groups.get(owner.get(s.model_id)!) ?? []), s])
  const roots = [...groups.keys()].map((id) => here.get(id)!)
  // Two journeys with the same plain name are told apart by the names of their maps.
  const same = (title: string) => roots.filter((r) => r.title === title).length > 1
  const all = roots.map((r): Journey => ({ id: r.model_id, title: same(r.title) ? r.name : r.title, kind: r.kind,
    maps: groups.get(r.model_id)!.sort((a, b) => depth.get(a.model_id)! - depth.get(b.model_id)!) }))
    .sort((a, b) => a.title.localeCompare(b.title))
  const ids = all.filter((j) => j.kind === 'CustomerFacing').map((j) => j.id)
  const order = layers(ids, links.map((l) => ({ source: owner.get(l.from_model_id) ?? '', target: owner.get(l.to_model_id) ?? '' })).filter((l) => l.source !== l.target)).flat()
  return { main: order.map((id) => all.find((j) => j.id === id)!), support: all.filter((j) => j.kind !== 'CustomerFacing'), owner }
}
