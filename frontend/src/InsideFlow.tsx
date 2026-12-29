// The steps inside an activity over time, drawn like a flow shop: a row for each step, and
// each item passing down through them. Positions, widths and totals come from the server.

import { useState } from 'react'

import type { InsideView } from './api'
import { MissingTime } from './MissingTime'

export function InsideFlow({ inside, selected, readOnly, onSelect, onTime }: {
  inside: InsideView
  selected: string | null
  readOnly: boolean
  onSelect: (id: string) => void
  onTime: (id: string, text: string) => Promise<string | null>
}) {
  const [items, setItems] = useState(1)
  const run = inside.runs.find((r) => r.items === items)
  const one = inside.unit
  return (
    <section className="inside" aria-label={`Steps inside ${inside.name}`} data-testid="inside-flow">
      <div className="inside-head">
        <p>
          {inside.reason}
          {inside.one && <><strong>{inside.missing ? 'At least ' : ''}{inside.one}</strong> for one {one} to go through these steps. </>}
          {inside.pace && <><strong>{inside.pace.name}</strong> sets the pace: at best, one {one} every {inside.pace.every}. </>}
        </p>
        {inside.runs.length > 0 && (
          <div className="segmented" role="group" aria-label={`How many in a row (${one})`}>
            {inside.runs.map((r) => (
              <button key={r.items} aria-pressed={items === r.items} onClick={() => setItems(r.items)}>
                {r.items === 1 ? `One ${one}` : `${r.items} in a row`}
              </button>
            ))}
          </div>
        )}
      </div>
      <ol className="inside-rows">
        {inside.steps.map((s) => (
          <li key={s.activity_id} className={`${selected === s.activity_id ? 'selected' : ''} ${inside.pace?.activity_id === s.activity_id ? 'is-pace' : ''}`} data-testid="inside-row">
            <button className="story-name" aria-pressed={selected === s.activity_id} onClick={() => onSelect(s.activity_id)} title="Show the details of this step">
              <strong>{s.name}</strong>
              <span>{[s.team, inside.pace?.activity_id === s.activity_id && 'sets the pace', s.has_fixed && 'has to stay'].filter(Boolean).join(', ')}</span>
            </button>
            {s.time === null && !readOnly
              ? <div className="story-track"><MissingTime id={s.activity_id} name={s.name} onTime={onTime} placeholder="How long? e.g. 5 min" /></div>
              : (
                <div className="inside-track" aria-hidden="true" onClick={() => onSelect(s.activity_id)}>
                  {run?.bars.filter((b) => b.activity_id === s.activity_id).map((b) => (
                    <span key={b.item} className={`inside-bar ${b.item % 2 ? '' : 'even'}`} style={{ left: `${b.start}%`, width: `${b.width}%` }}>
                      {s.fixed > 0 && <i style={{ width: `${s.fixed}%` }} />}
                      {items > 1 && <b>{b.item}</b>}
                    </span>
                  ))}
                </div>
              )}
            <span className="inside-time">{s.time ?? (readOnly ? 'no time yet' : '')}</span>
          </li>
        ))}
      </ol>
      {run && <p className="inside-scale" aria-hidden="true"><span>0</span><span>{run.total}</span></p>}
      <p className="muted inside-notes">
        {items > 1 && run && <>{items} in a row take {run.total}. Each step works on one {one} at a time, and the next one waits its turn. </>}
        {inside.gap && <>The whole step is recorded as {inside.gap.of}. The other {inside.gap.time} ({inside.gap.share_display}) is not in any of these steps. </>}
        {inside.in_listed_order && <>These steps are not connected yet, so they are shown in the order they are listed. </>}
      </p>
    </section>
  )
}
