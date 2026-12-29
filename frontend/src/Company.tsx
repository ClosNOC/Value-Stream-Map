// The company view: every value stream, what each depends on, and where to look first.
// Everything shown comes from the server's company projection.

import '@xyflow/react/dist/style.css'
import { useCallback, useEffect, useState } from 'react'

import { ApiError, api, type CompanyView, type Dependency, type LinkKind, type Target } from './api'
import { Chain } from './Chain'
import { Tag } from './Panels'
import { StartHere } from './StartHere'
import { FolderIcon, Problems, Shell, companyHref } from './Shell'

const LINK_LABEL: Record<LinkKind, string> = {
  Triggers: 'triggers', Supplies: 'supplies', Supports: 'supports', SegmentOf: 'is part of',
}
const KIND_LABEL: Record<Dependency['kind'], string> = {
  Function: 'Function', Site: 'Site', System: 'System', ExternalParty: 'Outside party', Customer: 'Customer',
}

export function TargetList({ targets, showStream, onOpen }: {
  targets: Target[]
  showStream: boolean
  onOpen: (t: Target) => void
}) {
  if (targets.length === 0) return <p className="muted">Nothing stands out yet in what has been recorded.</p>
  const groups = new Map<string, Target[]>()
  for (const t of targets) groups.set(t.category, [...(groups.get(t.category) ?? []), t])
  return (
    <div className="targets" data-testid="targets">
      {[...groups.entries()].map(([category, items]) => (
        <section key={category} className={`target-group target-${category}`}>
          <h4>{items[0].category_title ?? TARGET_TITLE[category] ?? category} <span className="count">{items.length}</span></h4>
          <ul>{items.slice(0, FIRST).map((t, k) => <TargetItem key={k} t={t} showStream={showStream} onOpen={onOpen} />)}</ul>
          {items.length > FIRST && (
            <details>
              <summary>{items.length - FIRST} more</summary>
              <ul>{items.slice(FIRST).map((t, k) => <TargetItem key={k} t={t} showStream={showStream} onOpen={onOpen} />)}</ul>
            </details>
          )}
        </section>
      ))}
    </div>
  )
}

const FIRST = 4

/** The first of each kind of evidence, at most three. The server sends them most pressing first. */
// eslint-disable-next-line react-refresh/only-export-components
export function topTargets(targets: Target[]): Target[] {
  const kinds = new Set<string>()
  return targets.filter((t) => !kinds.has(t.category) && kinds.add(t.category)).slice(0, 3)
}

function TargetItem({ t, showStream, onOpen }: { t: Target; showStream: boolean; onOpen: (t: Target) => void }) {
  return (
    <li data-testid="target">
      <button className="target-main" onClick={() => onOpen(t)} title="Show on the map">
        {showStream && t.stream && <span className="target-stream">{t.stream}</span>}
        <span className="target-title">{t.title}</span>
      </button>
      <p>{t.evidence}</p>
      {t.caution && <p className="target-caution">{t.caution}</p>}
    </li>
  )
}

const TARGET_TITLE: Record<string, string> = {
  capacity: 'Capacity constraints', risk: 'High-risk activities', delay: 'Where the lead time goes',
  quality: 'Quality of hand-offs', queue: 'Waiting between activities', data: 'Missing data',
}

export function Company({ organization, open }: { organization?: string; open: (versionId: string, entity?: string) => void }) {
  // '-' in the address stands for maps that are not filed under a company.
  const filed = organization === '-' ? '' : organization
  const [company, setCompany] = useState<CompanyView | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const [kinds, setKinds] = useState<Set<Dependency['kind']>>(new Set())
  const [expanded, setExpanded] = useState<string | null>(null)
  const [link, setLink] = useState({ from: '', to: '', kind: 'Triggers' as LinkKind, description: '' })

  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])
  const load = useCallback(() => api.company(filed).then(setCompany).catch(fail), [filed])
  useEffect(() => { load() }, [load])

  if (!company) return <Shell at="company"><p className="muted">{problems.join(' ') || 'Putting the company picture together…'}</p></Shell>

  // An improved version is a plan for the same work, so it is not drawn as one more stream.
  const today = company.streams.filter((s) => !s.improves_model_id)
  const plans = company.streams.length - today.length
  const plain = (s: CompanyView['streams'][number]) => (today.filter((x) => x.title === s.title).length > 1 ? s.name : s.title)
  const name = (id: string) => { const s = company.streams.find((x) => x.model_id === id); return s ? (s.improves_model_id ? s.name : plain(s)) : id }
  const shown = company.dependencies.filter((d) => kinds.size === 0 || d.kinds.some((k) => kinds.has(k)))
  const analysable = company.targets.filter((t) => t.category !== 'data')
  const gaps = company.targets.filter((t) => t.category === 'data')

  const download = async () => {
    const doc = await api.exportCompany(filed)
    const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url; a.download = `${company.organization ?? 'company'}.vsm-company.json`; a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <Shell at="company" wide>
      <header className="page-head with-actions">
        <div>
          <h1>{filed === '' ? 'Maps not filed under a company' : (filed ?? company.organization ?? 'All companies')}: value and supply chain</h1>
          <p className="lede">Every stream of work in one picture: what feeds what, what they all lean on, and where to look first.</p>
        </div>
        {company.streams.length > 0 && <button onClick={download} title="Every map and link in one file">Download backup</button>}
      </header>

      {company.companies.length > 1 && (
        <nav className="folders" aria-label="Companies">
          <a href="#/company" aria-current={filed === undefined ? 'page' : undefined}>Everything</a>
          {company.companies.map((c) => (
            <a key={c.name} href={companyHref(c.name)} aria-current={filed !== undefined && filed.toLowerCase() === c.name.toLowerCase() ? 'page' : undefined}>
              <FolderIcon />{c.name || 'Not filed yet'} <span className="count">{c.maps}</span>
            </a>
          ))}
        </nav>
      )}

      <Problems problems={problems} onDismiss={() => setProblems([])} />

      {company.streams.length === 0 ? (
        <div className="empty">
          <p><strong>There is nothing to connect yet.</strong></p>
          <p>The company view fills in once you have maps. <a href="#/">Start a map</a>.</p>
        </div>
      ) : (
        <div className="company-body">
          <section aria-label="Where to look first" className="start-here">
            <h2>Start here <Tag tag="X" /></h2>
            {analysable.length === 0
              ? <p className="muted">Nothing stands out yet. Record times and risks on the maps, and the places to look appear here.</p>
              : <><StartHere {...company.start} onOpen={(p) => open(p.version_id!, p.activity_id)} />
                <TargetList targets={topTargets(analysable)} showStream onOpen={(t) => open(t.version_id!, t.entity_ids[0])} /></>}
            <p className="muted">{company.note}</p>
            {analysable.length > 3 && (
              <details className="gaps">
                <summary>Show all {analysable.length} places to look</summary>
                <TargetList targets={analysable} showStream onOpen={(t) => open(t.version_id!, t.entity_ids[0])} />
              </details>
            )}
            {gaps.length > 0 && (
              <details className="gaps">
                <summary>What we cannot tell yet, and what to record to find out ({gaps.length})</summary>
                <TargetList targets={gaps} showStream onOpen={(t) => open(t.version_id!, t.entity_ids[0])} />
              </details>
            )}
          </section>

          <section aria-label="Value chain">
            <h2>How the streams connect</h2>
            <p className="muted">Read it left to right: suppliers, then your streams, then customers. A solid arrow means one stream starts or feeds the next. Dashed boxes are support work. Click any stream to open its map.</p>
            {plans > 0 && <p className="muted">{plans === 1 ? 'One improved version is' : `${plans} improved versions are`} left out: a plan is not counted twice.</p>}
            <Chain company={{ ...company, streams: today.map((s) => ({ ...s, name: plain(s) })), links: company.links.filter((l) => today.some((s) => s.model_id === l.from_model_id) && today.some((s) => s.model_id === l.to_model_id)) }} labels={LINK_LABEL} open={open} />
          </section>

          <div className="company-depends">

            <section aria-label="Dependencies">
              <h2>What depends on what</h2>
              <p className="muted">Each team, site, system and outside party, and how many steps in each stream rely on it. The most widely shared come first, because those are the ones that hurt most when they stop. Click a name to see the steps.</p>
              <div className="chips" role="group" aria-label="Filter by kind">
                {(Object.keys(KIND_LABEL) as Dependency['kind'][]).map((k) => (
                  <button key={k} aria-pressed={kinds.has(k)} onClick={() => {
                    const next = new Set(kinds); if (next.has(k)) next.delete(k); else next.add(k); setKinds(next)
                  }}>{KIND_LABEL[k]}</button>
                ))}
              </div>
              <table className="matrix" data-testid="dependency-matrix">
                <thead>
                  <tr><th>Depends on</th><th>Kind</th>{today.map((s) => <th key={s.model_id} className="matrix-stream">{plain(s)}</th>)}</tr>
                </thead>
                <tbody>
                  {shown.map((d) => {
                    const key = `${d.kind}:${d.name}`
                    return [
                      <tr key={key} className={expanded === key ? 'open' : ''}>
                        <th><button className="link" aria-expanded={expanded === key} onClick={() => setExpanded(expanded === key ? null : key)}>{d.name}</button></th>
                        <td>{d.kinds.map((k) => KIND_LABEL[k]).join(', ')}</td>
                        {today.map((s) => {
                          const cell = d.streams.find((x) => x.model_id === s.model_id)
                          return <td key={s.model_id} className={cell ? 'hit' : ''}>{cell ? (cell.activities.length || '•') : ''}</td>
                        })}
                      </tr>,
                      expanded === key && (
                        <tr key={`${key}:detail`} className="detail">
                          <td colSpan={2 + today.length}>
                            {d.roles.length > 0 && <p className="muted">Role: {d.roles.join(', ')}</p>}
                            {d.streams.map((s) => (
                              <p key={s.model_id}><strong>{s.name}:</strong>{' '}
                                {s.activities.length === 0 ? <span className="muted">shown on the map, not connected to an activity</span>
                                  : s.activities.map((a) => <button key={a.id} className="link" onClick={() => open(s.version_id, a.id)}>{a.name}</button>)}
                              </p>
                            ))}
                          </td>
                        </tr>
                      ),
                    ]
                  })}
                </tbody>
              </table>
            </section>
          </div>

          <section aria-label="Links between streams" className="links">
            <h2>Links between streams</h2>
            <ul className="plain">
              {company.links.map((l) => (
                <li key={l.id}>
                  <span><strong>{name(l.from_model_id)}</strong> {LINK_LABEL[l.kind]} <strong>{name(l.to_model_id)}</strong>{l.description && <span className="muted"> — {l.description}</span>}</span>
                  <button className="link" aria-label={`Remove link from ${name(l.from_model_id)} to ${name(l.to_model_id)}`}
                    onClick={() => api.removeLink(l.id).then(load).catch(fail)}>remove</button>
                </li>
              ))}
              {company.links.length === 0 && <li className="muted">No links yet. Add one below to show how two streams depend on each other.</li>}
            </ul>
            <form className="row link-form" onSubmit={(e) => {
              e.preventDefault()
              api.addLink(link.from, link.to, link.kind, link.description).then(() => { setLink({ ...link, description: '' }); return load() }).catch(fail)
            }}>
              <select aria-label="From stream" value={link.from} onChange={(e) => setLink({ ...link, from: e.target.value })}>
                <option value="">From stream…</option>
                {company.streams.map((s) => <option key={s.model_id} value={s.model_id}>{s.name}</option>)}
              </select>
              <select aria-label="Link kind" value={link.kind} onChange={(e) => setLink({ ...link, kind: e.target.value as LinkKind })}>
                {(Object.keys(LINK_LABEL) as LinkKind[]).map((k) => <option key={k} value={k}>{LINK_LABEL[k]}</option>)}
              </select>
              <select aria-label="To stream" value={link.to} onChange={(e) => setLink({ ...link, to: e.target.value })}>
                <option value="">To stream…</option>
                {company.streams.map((s) => <option key={s.model_id} value={s.model_id}>{s.name}</option>)}
              </select>
              <input aria-label="Link description" placeholder="What passes between them" value={link.description} onChange={(e) => setLink({ ...link, description: e.target.value })} />
              <button disabled={!link.from || !link.to || link.from === link.to}>Add link</button>
            </form>
          </section>
        </div>
      )}
    </Shell>
  )
}
