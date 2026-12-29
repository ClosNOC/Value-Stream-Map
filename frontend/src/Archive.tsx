// Maps that were put away. Nothing is deleted; one click brings a map back.

import { useEffect, useState } from 'react'

import { ApiError, api, type ArchivedMap } from './api'
import { Problems, Shell, homeHref } from './Shell'

export function Archive({ open }: { open: (versionId: string) => void }) {
  const [maps, setMaps] = useState<ArchivedMap[] | null>(null)
  const [back, setBack] = useState<ArchivedMap | null>(null)
  const [busy, setBusy] = useState(false)
  const [problems, setProblems] = useState<string[]>([])
  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])
  useEffect(() => { api.listArchive().then(setMaps).catch(fail) }, [])

  const restore = async (m: ArchivedMap) => {
    setBusy(true)
    try { await api.restore(m.model_id); setBack(m); setMaps(await api.listArchive()) } catch (e) { fail(e) } finally { setBusy(false) }
  }

  return (
    <Shell at="home">
      <header className="page-head">
        <h1>Archived maps</h1>
        <p className="lede">Maps you put away. They are kept as they were, and left out of every page, of the advice, and of backup files.</p>
      </header>
      <Problems problems={problems} onDismiss={() => setProblems([])} />
      {back && <p className="notice" role="status">“{back.name}” is back. <a href={homeHref(back.organization ?? '')}>Go to {back.organization || 'the maps without a company'}</a></p>}
      {maps?.length === 0 && <p className="empty">Nothing is archived. To archive a map, open it and choose More, Archive this map.</p>}
      <ul className="archive-list" aria-label="Archived maps">
        {maps?.map((m) => (
          <li key={m.model_id}>
            <div>
              <strong>{m.name}</strong>
              <span>{m.organization || 'No company'}, archived {new Date(m.archived_at).toLocaleDateString()}{m.with_it.length > 0 && `. With it: ${m.with_it.join(', ')}`}</span>
            </div>
            <button className="link" onClick={() => open(m.version_id)}>Look at it</button>
            <button disabled={busy} aria-label={`Bring back ${m.name}`} onClick={() => restore(m)}>Bring back</button>
          </li>
        ))}
      </ul>
    </Shell>
  )
}
