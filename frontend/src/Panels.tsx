// Performance dashboard, explanation dialog and issues panel.
// Source metrics and project extensions are shown under separate headings.

import { useState } from 'react'

import type { AnalysisView, IssueView, MetricResult } from './api'

const TAG_TITLE: Record<string, string> = {
  S: 'Stated in the reference text',
  F: 'Read from a figure in the reference',
  P: 'Provisional: awaiting reference material',
  X: 'Project extension, not from the reference',
}

const TAG_LABEL: Record<string, string> = {
  S: 'From the book', F: 'From the book’s figures', P: 'Provisional', X: 'Our own rule',
}

/** Where a rule or number comes from, in words. The letter code stays in the tooltip. */
export function Tag({ tag, citation }: { tag: string; citation?: string | null }) {
  const where = citation?.replace(/^\[|\]$/g, '')
  return (
    <span className={`tag tag-${tag}`} title={`${TAG_TITLE[tag] ?? ''} (source tag ${tag})`}>
      {TAG_LABEL[tag] ?? tag}{where ? ` · ${where}` : ''}
    </span>
  )
}

const SEVERITY_LABEL: Record<string, string> = { warning: 'Worth checking', error: 'Needs fixing' }

function MetricCard({ m, onExplain }: { m: MetricResult; onExplain: (m: MetricResult) => void }) {
  const ok = m.state === 'value'
  return (
    <button className={`metric ${ok ? '' : 'metric-missing'}`} onClick={() => onExplain(m)}
      data-testid={`metric-${m.id}`} title="Show how this was calculated">
      <span className="metric-label">{m.label}</span>
      <span className="metric-value">{ok ? m.display : m.state === 'incomplete' ? 'Not enough data yet' : 'Cannot be worked out'}</span>
      {!ok && <span className="metric-reason">{m.reason}</span>}
    </button>
  )
}

export function Explanation({ m, names, onClose, onSelect }: {
  m: MetricResult
  names: Map<string, string>
  onClose: () => void
  onSelect: (id: string) => void
}) {
  const e = m.explanation
  return (
    <div className="dialog-backdrop" onClick={onClose}>
      <div className="dialog" role="dialog" aria-label={`How ${m.label} was calculated`} onClick={(ev) => ev.stopPropagation()}>
        <header>
          <h3>{m.label}</h3>
          <button className="link" onClick={onClose}>Close</button>
        </header>
        <p className="dialog-value">
          {m.state === 'value' ? m.display : m.reason}
          <Tag tag={m.tag} citation={m.citation} />
        </p>
        <p className="muted">This figure is {(m.kind ?? 'calculated').toLowerCase()}. Its definition is in {m.spec}.</p>
        {(m.entity_ids?.length ?? 0) > 0 && m.state !== 'value' && (
          <p>Look at: {m.entity_ids!.map((id) => (
            <button key={id} className="link" onClick={() => { onSelect(id); onClose() }}>{names.get(id) ?? id}</button>
          ))}</p>
        )}
        {e && (
          <>
            <h4>How it is worked out</h4>
            <p>{e.formula}</p>
            <h4>What went into it</h4>
            <table className="inputs">
              <thead><tr><th>Step</th><th>What</th><th>Value</th><th>Kind</th><th>Where it came from</th></tr></thead>
              <tbody>
                {e.inputs.map((i, k) => (
                  <tr key={k}>
                    <td>{names.get(i.entity_id) ?? i.entity_id}</td>
                    <td>{i.attribute.replaceAll('_', ' ')}</td>
                    <td>{i.value === null || i.value === undefined ? 'missing' : `${Number(i.value.toFixed(4))} ${i.unit ?? ''}`}</td>
                    <td>{i.kind}</td>
                    <td>{i.source ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <h4>What it assumes</h4>
            <ul>{e.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          </>
        )}
      </div>
    </div>
  )
}

export function Dashboard({ analysis, onExplain }: { analysis: AnalysisView; onExplain: (m: MetricResult) => void }) {
  const graph = analysis.structure === 'graph'
  return (
    <section className="dashboard" aria-label="Performance">
      <h3>How this stream performs <Tag tag="F" citation="[FIG 1.2, FIG 1.4]" /></h3>
      {analysis.source_metrics.length === 0 && <p className="muted">Add a few steps and their times, and the totals appear here.</p>}
      {graph ? (
        <p className="notice-plain" data-testid="source-metrics">
          This map splits into branches. The book’s four totals only cover a single line of steps, so the
          figures below follow this project’s own rules for branching maps.
        </p>
      ) : (
        <div className="metrics" data-testid="source-metrics">
          {analysis.source_metrics.map((m) => <MetricCard key={m.id} m={m} onExplain={onExplain} />)}
        </div>
      )}
      {analysis.extension_metrics.length > 0 && (
        <>
          <h3>Also worth knowing <Tag tag="X" /></h3>
          <div className="metrics" data-testid="extension-metrics">
            {analysis.extension_metrics.map((m) => <MetricCard key={m.id} m={m} onExplain={onExplain} />)}
          </div>
        </>
      )}
    </section>
  )
}

export function Issues({ issues, readOnly, onSelect, onAcknowledge }: {
  issues: IssueView[]
  readOnly: boolean
  onSelect: (ids: string[]) => void
  onAcknowledge: (issue: IssueView, reason: string) => void
}) {
  const [open, setOpen] = useState<number | null>(null)
  const [reason, setReason] = useState('')
  const active = issues.filter((i) => !i.acknowledgement).length
  return (
    <section className="issues" aria-label="Issues">
      <h3>Things to check <span className="count">{active}</span></h3>
      {issues.length === 0 && <p className="muted">Nothing to flag. The map follows every rule.</p>}
      <ul>
        {issues.map((issue, k) => (
          <li key={k} className={`issue issue-${issue.severity} ${issue.acknowledgement ? 'acknowledged' : ''}`} data-testid="issue">
            <button className="issue-main" onClick={() => onSelect(issue.entity_ids ?? [])}
              disabled={(issue.entity_ids?.length ?? 0) === 0} title="Show on the map">
              <span className="issue-severity">{SEVERITY_LABEL[issue.severity] ?? issue.severity}</span>
              <span>{issue.message}</span>
            </button>
            <div className="issue-meta">
              <span title="The rule that raised this">Rule {issue.rule_id}</span>
              <Tag tag={issue.tag} citation={issue.citation} />
              {issue.acknowledgement
                ? <span className="muted">Accepted by {issue.acknowledgement.user}: {issue.acknowledgement.reason}</span>
                : issue.severity === 'warning' && !readOnly && open !== k
                  && <button className="link" onClick={() => { setOpen(k); setReason('') }}>Accept as it is</button>}
            </div>
            {open === k && (
              <form className="row" onSubmit={(e) => { e.preventDefault(); onAcknowledge(issue, reason); setOpen(null) }}>
                <input aria-label="Reason" autoFocus value={reason} placeholder="Why is this fine as it is?" onChange={(e) => setReason(e.target.value)} />
                <button disabled={!reason.trim()}>Save</button>
                <button type="button" className="link" onClick={() => setOpen(null)}>Cancel</button>
              </form>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
