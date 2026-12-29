// Before and after: a map beside the one it improves. Everything shown is computed by the
// server; this file only lays it out.

import { useEffect, useState } from 'react'

import { ApiError, api, type Comparison, type StepBrief } from './api'
import { Key, Track } from './TimeBar'

const KIND_WORD: Record<string, string> = { Work: 'work', Stock: 'stock', Transport: 'transport' }

function Steps({ title, empty, steps }: { title: string; empty: string; steps: StepBrief[] }) {
  return (
    <section className="compare-steps">
      <h4>{title} <span className="count">{steps.length}</span></h4>
      {steps.length === 0 ? <p className="muted">{empty}</p> : (
        <ul>
          {steps.map((s) => (
            <li key={s.id}>
              <strong>{s.name}</strong>
              <span className="muted"> {s.what ?? `${KIND_WORD[s.step_kind]}, ${s.lead_time ?? 'no time recorded'}`}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export function Compare({ versionId, revision, openBefore }: {
  versionId: string
  revision: unknown  // changes whenever the map is edited, so the comparison is fetched again
  openBefore: (versionId: string) => void
}) {
  const [c, setC] = useState<Comparison | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    api.comparison(versionId).then((r) => { if (live) { setC(r); setProblem(null) } })
      .catch((e) => { if (live) setProblem(e instanceof ApiError ? e.problems.join(' ') : String(e)) })
    return () => { live = false }
  }, [versionId, revision])

  if (problem) return <div className="compare"><p className="problems" role="alert">{problem}</p></div>
  if (!c) return <div className="compare"><p className="muted">Putting the two maps side by side…</p></div>
  if (c.state !== 'value') return <div className="compare"><p className="empty">{c.reason}</p></div>

  return (
    <div className="compare" data-testid="comparison">
      <header className="compare-head">
        <h2>{c.headline ?? 'Before and after'}</h2>
        <p className="muted">
          Today is “{c.before_name}”. <button className="link" onClick={() => openBefore(c.before_version_id!)}>Open today’s map</button>
        </p>
      </header>

      <section className="compare-bars" aria-label="Time, to the same scale">
        <div className="compare-bars-head"><h4>The same scale for both</h4><Key /></div>
        {([['Today', c.before_bar!], ['Improved', c.after_bar!]] as const).map(([label, bar]) => (
          <div key={label} className="compare-bar">
            <span className="compare-bar-label"><strong>{label}</strong> {bar.total ?? ''}</span>
            {bar.state === 'value'
              ? <div style={{ width: `${bar.scale ?? 100}%` }}><Track bar={bar} /></div>
              : <p className="muted">{bar.reason}</p>}
          </div>
        ))}
      </section>

      <table className="compare-table">
        <thead><tr><th>What</th><th>Today</th><th>Improved</th><th>Change</th></tr></thead>
        <tbody>
          {c.rows!.map((r) => (
            <tr key={r.id}>
              <th>{r.label}</th>
              <td className={r.before ? '' : 'missing'}>{r.before ?? 'not enough data'}</td>
              <td className={r.after ? '' : 'missing'}>{r.after ?? 'not enough data'}</td>
              <td className={`verdict-${r.verdict ?? 'none'}`}>{r.change}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {c.doubts!.map((n) => <p key={n} className="notice-ask" role="note">{n}</p>)}
      {c.notes!.map((n) => <p key={n} className="notice-plain">{n}</p>)}

      <div className="compare-lists">
        <Steps title="Steps taken out" empty="Nothing has been taken out yet." steps={c.removed!} />
        <Steps title="Steps that change" empty="No step has been changed yet." steps={c.changed!} />
        <Steps title="Steps added" empty="Nothing has been added yet." steps={c.added!} />
      </div>
      <p className="muted">{c.unchanged} {c.unchanged === 1 ? 'step stays' : 'steps stay'} as they are. The improved map is a design: its times are what you intend, not what has been measured.</p>
    </div>
  )
}
