import { useState } from 'react'

import type { Bundle, Operation } from './api'
import { readTime, type Unit } from './entry'

type Change = (make: (b: Bundle) => Operation[]) => Promise<boolean>

/** Asks whether a step's time has to stay, when the charter gives a reason to ask. The answer
 * is kept with the step, "no" included, so it is asked once. */
export function FixedQuestion({ id, name, says, change }: { id: string; name: string; says: string; change: Change }) {
  const [part, setPart] = useState<string | null>(null)
  const [wrong, setWrong] = useState(false)
  const answer = (time: { value: number; unit: Unit } | null, reason: string | null = says) =>
    change(() => [{ op: 'update_node', id, changes: { fixed_time: { time, reason } } }])
  const savePart = () => {
    const t = readTime(part ?? '', 'min')
    if (t && t.value > 0) answer(t); else setWrong(true)
  }
  return (
    <span className="fixed-question" role="group" aria-label={`Does the time of ${name} have to stay?`}>
      <span>Your charter says “{says}”. Does this time have to stay?</span>
      {part === null ? (
        <>
          <button onClick={() => answer(null)}>All of it</button>
          <button onClick={() => setPart('')}>A part</button>
          <button onClick={() => answer({ value: 0, unit: 'min' }, null)}>No</button>
        </>
      ) : (
        <>
          <input autoFocus value={part} aria-label={`How much of ${name} has to stay?`} placeholder="How much? e.g. 90 min" autoComplete="off"
            aria-invalid={wrong || undefined} onChange={(e) => { setPart(e.target.value); setWrong(false) }}
            onKeyDown={(e) => { if (e.key === 'Enter') savePart(); if (e.key === 'Escape') { e.stopPropagation(); setPart(null) } }} />
          <button onClick={savePart}>Save</button>
          <button className="link" onClick={() => setPart(null)}>Back</button>
          {wrong && <span className="field-wrong" role="alert">“{part}” is not a time. Try 30 min, 2 h or 1.5 days.</span>}
        </>
      )}
    </span>
  )
}
