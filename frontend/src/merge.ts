// Two people on one map. When someone else changed it first, an edit can still go in if it
// touches something they left alone; if they changed the same thing, a person has to look.

import type { ModelGraph, Operation } from './api'

type Side = { graph: ModelGraph; scope?: unknown }
type Item = Record<string, unknown> | undefined

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
const find = (g: ModelGraph, id: string) => [...(g.nodes ?? []), ...(g.edges ?? [])].find((x) => x.id === id) as Item

/** Whether these edits, made on `seen`, would overwrite something that is different in `now`. */
export function overwrites(ops: Operation[], seen: Side, now: Side): boolean {
  return ops.some((op) => {
    switch (op.op) {
      case 'add_node': case 'add_edge': return false
      case 'update_node': case 'update_edge': {
        const a = find(seen.graph, op.id), b = find(now.graph, op.id)
        if (!a) return false // added by the same edit
        return !b || Object.keys(op.changes).some((k) => !same(a[k], b[k]))
      }
      case 'remove_node': case 'remove_edge': return !same(find(seen.graph, op.id), find(now.graph, op.id))
      case 'set_header': return Object.keys(op).some((k) => k !== 'op' && k !== 'settings' && !same((seen.graph as Item)![k], (now.graph as Item)![k]))
        || Object.keys((op.settings as object | undefined) ?? {}).some((k) => !same(((seen.graph as Item)!.settings as Item)?.[k], ((now.graph as Item)!.settings as Item)?.[k]))
      case 'set_scope': return !same(seen.scope, now.scope)
      default: return true
    }
  })
}
