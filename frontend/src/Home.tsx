// Home is one company: what it does for its customers, in the order it happens, and the work
// that supports it. Another company is one click away.

import { useEffect, useState } from 'react'

import { ApiError, api, type CompanyView, type ModelSummary } from './api'
import { journeys, type Journey } from './journeys'
import { Picture, pictureFor } from './Pictures'
import { StartHere } from './StartHere'
import { Welcome } from './Welcome'
import { FolderIcon, Problems, Shell, carriersHref, companyHref, homeHref, rememberCompany, savedCompany } from './Shell'

const LINK_WORD: Record<string, string> = { Triggers: 'starts', Supplies: 'supplies', Supports: 'supports', SegmentOf: 'is part of' }
const versionName = (i: number) => (i === 0 ? 'Today' : i === 1 ? 'Improved' : `Improved ${i}`)

function Card({ j, says, open }: { j: Journey; says: string[]; open: (versionId: string) => void }) {
  const today = j.maps[0]
  return (
    <article className="journey-card" aria-label={j.title} data-testid="journey-card">
      <button className="journey-open" onClick={() => open(today.version_id)}>
        <span className="journey-icon"><Picture name={pictureFor(j.title, null)} /></span>
        <strong>{j.title}</strong>
        <span className="journey-flow">From: {today.request}<br />To: {today.deliverable}</span>
        <span className="journey-time">{today.total ? <>{today.at_least && 'at least '}<b>{today.total}</b></> : today.activities > 0 ? `${today.activities} steps, no times yet` : 'Empty: no steps yet'}</span>
      </button>
      {j.maps.length > 1 && (
        <div className="journey-versions" role="group" aria-label={`Versions of ${j.title}`}>
          {j.maps.map((m, i) => <button key={m.model_id} title={m.name} onClick={() => open(m.version_id)}>{versionName(i)}{m.total && <span>{m.total}</span>}</button>)}
        </div>
      )}
      {says.map((s) => <p key={s} className="journey-says">{s}</p>)}
    </article>
  )
}

function CompanyHome({ name, view, models, open }: { name: string; view: CompanyView; models: ModelSummary[]; open: (versionId: string, entity?: string) => void }) {
  const { main, support, owner } = journeys(view.streams, models, view.links)
  const titles = new Map([...main, ...support].map((j) => [j.id, j.title]))
  const says = (j: Journey) => [...new Set(view.links.filter((l) => owner.get(l.from_model_id) === j.id && owner.get(l.to_model_id) !== j.id)
    .map((l) => `${LINK_WORD[l.kind]} ${titles.get(owner.get(l.to_model_id)!)}`))]
  const { volume, time } = view.start
  return (
    <>
      <header className="page-head with-actions">
        <div>
          <h1>{name || 'Maps without a company'}</h1>
          <p className="lede">{name ? 'What it does for its customers, and how long that takes. Pick one to open it.' : 'To file one, open it and fill in Organization under More, Map settings.'}</p>
        </div>
        <div className="home-buttons">
          <a className="button" href="#/companies">Change company</a>
          <a className="button primary" href="#/new">Start a new map</a>
        </div>
      </header>
      {(volume || time) && (
        <section className="home-start" aria-label="Where to start">
          <h2>Where to start</h2>
          <StartHere volume={volume} time={time} onOpen={(p) => open(p.version_id!, p.activity_id)} />
        </section>
      )}
      {main.length > 0 && (
        <section aria-label="For the customer">
          <h2>For the customer</h2>
          <div className="journeys">{main.map((j) => <Card key={j.id} j={j} says={says(j)} open={open} />)}</div>
        </section>
      )}
      {support.length > 0 && (
        <section aria-label="Behind the scenes" className="behind">
          <h2>Behind the scenes</h2>
          <div className="journeys is-support">{support.map((j) => <Card key={j.id} j={j} says={says(j)} open={open} />)}</div>
        </section>
      )}
      {view.streams.length > 0 && (
        <section className="home-next" aria-label="What next">
          {view.streams.length > 1 && <p><a href={companyHref(name)}>See what depends on what, and everything worth a look</a></p>}
          <p><a href={carriersHref(name)}>See which carrier to call first for a load</a></p>
        </section>
      )}
    </>
  )
}

export function Home({ organization, choose, open }: { organization?: string; choose?: boolean; open: (versionId: string, entity?: string) => void }) {
  const [models, setModels] = useState<ModelSummary[] | null>(null)
  const [view, setView] = useState<CompanyView | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])
  const [archived, setArchived] = useState(0)
  const load = () => {
    api.listModels().then(setModels).catch(fail)
    api.listArchive().then((a) => setArchived(a.length)).catch(() => {})
  }
  useEffect(load, [])

  const folders = new Map<string, { name: string; maps: number }>()
  for (const m of models ?? []) {
    const name = (m.organization ?? '').trim(), key = name.toLowerCase()
    folders.set(key, { name: folders.get(key)?.name ?? name, maps: (folders.get(key)?.maps ?? 0) + 1 })
  }
  const companies = [...folders.values()].sort((a, b) => (a.name === '' ? 1 : b.name === '' ? -1 : a.name.localeCompare(b.name)))
  // The company asked for, else the one last worked in, else the only one there is.
  const wanted = choose ? null : organization ?? savedCompany()
  const at = choose ? undefined : (wanted === null ? undefined : folders.get(wanted.trim().toLowerCase())) ?? (organization === undefined && companies.length === 1 ? companies[0] : undefined)
  const name = at?.name
  useEffect(() => {
    if (name === undefined) return
    let live = true
    rememberCompany(name)
    api.company(name).then((v) => { if (live) setView(v) }).catch(fail)
    return () => { live = false }
  }, [name])

  return (
    <Shell at="home">
      <Problems problems={problems} onDismiss={() => setProblems([])} />
      {models === null ? problems.length === 0 && <p className="muted">Opening…</p>
        : models.length === 0 ? (
          <Welcome open={open} fail={fail} refresh={load} />
        ) : name !== undefined ? (view ? <CompanyHome name={name} view={view} models={models} open={open} /> : problems.length === 0 && <p className="muted">Opening {name || 'your maps'}…</p>) : (
          <>
            <header className="page-head with-actions">
              <div><h1>Which company?</h1><p className="lede">Pick the one you work with. This page then opens on it.</p></div>
              <div className="home-buttons"><a className="button" href="#/new">Start a new map</a></div>
            </header>
            <ul className="company-list" aria-label="Companies">
              {companies.map((c) => (
                <li key={c.name}><a href={homeHref(c.name)}><FolderIcon /><strong>{c.name || 'Not filed under a company yet'}</strong><span>{c.maps} {c.maps === 1 ? 'map' : 'maps'}</span></a></li>
              ))}
            </ul>
          </>
        )}
      {archived > 0 && <p className="home-archive"><a href="#/archive">Archived maps ({archived})</a></p>}
    </Shell>
  )
}
