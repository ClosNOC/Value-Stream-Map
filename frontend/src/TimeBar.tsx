// The drawn map's timeline, to scale: how much of the elapsed time each step takes, and how
// much of that is hands-on work. Every number and proportion comes from the server.

import type { TimeBarView } from './api'

const KIND_WORD: Record<string, string> = { Work: 'work step', Stock: 'stock waiting', Transport: 'transport' }

/** The bar itself: one segment per step, as wide as its share of the time. */
export function Track({ bar, selected, onSelect }: {
  bar: TimeBarView
  selected?: string | null
  onSelect?: (id: string) => void
}) {
  return (
    <ol className="timebar-track">
        {bar.segments.map((s) => (
          <li key={s.activity_id} className={`seg seg-${s.step_kind}`} style={{ flexGrow: s.share }}>
            <button aria-pressed={selected === s.activity_id} onClick={() => onSelect?.(s.activity_id)}
              title={`${s.name}: ${s.lead_time}, ${s.share_display} of the time (${KIND_WORD[s.step_kind]})`}
              aria-label={`${s.name}: ${s.lead_time}, ${s.share_display} of the time`}>
              <span className="seg-top">
                {s.share >= 6 && <><b>{s.name}</b><span>{s.lead_time} · {s.share_display}</span></>}
              </span>
              <span className="seg-hands"><i style={{ width: `${s.work_within ?? 0}%` }} /></span>
            </button>
          </li>
        ))}
    </ol>
  )
}

export function Key() {
  return (
    <ul className="timebar-key" aria-hidden="true">
      <li className="key-Stock">Waiting in stock</li>
      <li className="key-Transport">Moving</li>
      <li className="key-Work">A step of work</li>
      <li className="key-hands">Hands-on work</li>
    </ul>
  )
}
