// The whole map as one picture, and the first thing a map shows. A circle for each step, as big
// as its time; a lock where the time has to stay; the steps inside a step one click away.

import { useLayoutEffect, useRef, useState } from 'react'

import type { Bundle, Operation, OverviewLevel, OverviewStep, OverviewView, StartView, ValueView } from './api'
import { readTime } from './entry'
import { FixedQuestion } from './FixedQuestion'
import { CELL, END, START, planOverview, radius } from './plan'
import { OtherRouteNote, StartHere } from './StartHere'
import { PART, Picture, pictureFor } from './Pictures'

const plus = (time: string) => `+ ${time.replace('about ', '')}`

function Step({ s, spot, cell, selected, open, onSelect, onOpen }: {
  s: OverviewStep; spot: { x: number; y: number }; cell: number; selected: boolean; open: boolean; onSelect: () => void; onOpen: () => void
}) {
  const size = 2 * radius(s.size)
  const says = s.state === 'stays' ? 'has to stay' : s.state === 'part' ? `${s.stays} has to stay` : s.state === 'asks' ? 'may have to stay' : s.best ? 'most to gain' : null
  return (
    <li className={`ov-step is-${s.state} ${s.best ? 'is-best' : ''} ${s.main ? '' : 'is-side'}`} data-testid="overview-step"
      style={{ left: spot.x - cell / 2, top: spot.y - CELL.centre, width: cell, height: CELL.lane }}>
      <button className="ov-main" aria-pressed={selected} onClick={onSelect} title={s.why ?? 'Show the details of this step'}>
        <span className="ov-circle" style={{ width: size, height: size }}>
          <Picture name={pictureFor(s.name, s.kind)} />
          {s.state !== 'open' && <span className="ov-badge"><Picture name={s.state === 'asks' ? 'ask' : 'lock'} /></span>}
        </span>
        <span className="ov-words">
          <strong className={s.time ? '' : 'missing'}>{s.time ?? 'no time yet'}</strong>
          <span className="ov-name">{s.name}</span>
          {s.adds && <em className="ov-adds">{plus(s.adds)} of value</em>}
          {says && <em>{says}</em>}
        </span>
      </button>
      {s.inside > 0 && <button className="ov-inside" aria-expanded={open} onClick={onOpen}>{s.inside} {s.inside === 1 ? 'step' : 'steps'} inside {open ? '▴' : '▾'}</button>}
    </li>
  )
}

type Change = (make: (b: Bundle) => Operation[]) => Promise<boolean>

/** Value for the customer, building up along the journey, to the scale of the whole time. */
function ValueStrip({ v }: { v: ValueView }) {
  // A staircase: flat while nothing is added, climbing where value is. Its height is the total.
  let line = '0,100'
  let before = 0
  for (const step of v.steps) {
    const end = step.start + step.width
    line += ` ${end - step.value_width},${100 - before} ${end},${100 - step.level}`
    before = step.level
  }
  const adding = v.steps.filter((s) => s.adds)
  return (
    <section className="ov-value" aria-label="Value added so far" data-testid="value-strip">
      <h3>{!v.judged && v.none ? 'Value for the customer: no step is marked yet' : <>
        <b>{!v.complete && !v.none && 'At least '}{v.none ? 'No time' : v.total}</b> adds value for the customer, out of {v.whole}{v.share_display && <>: <b>{v.share_display}</b></>}</>}</h3>
      {!v.none && <>
        <div className="ov-stairs" role="img" aria-label={`Value added so far: ${adding.map((s) => `${s.so_far} after ${s.name}`).join('; ')}`}>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none">
            <polygon points={`${line} 100,100`} />
            <polyline points={line} />
          </svg>
          {v.steps.filter((s) => s.width > 0.5).map((s) => <span key={s.activity_id} style={{ left: `${s.start}%`, width: `${s.width}%` }} title={s.name} />)}
        </div>
        <ol>
          {adding.map((s, i) => <li key={s.activity_id}><b>{plus(s.adds!)}</b> {s.name}{i > 0 && <span> ({s.so_far} so far)</span>}</li>)}
          <li className="ov-flat">Flat: time passes, no value is added</li>
        </ol>
      </>}
      {(v.unknown.length > 0 || v.partly.length > 0) && <p>{v.unknown.length > 0 && `Hands-on time is missing for ${v.unknown.join(', ')}. `}{v.partly.length > 0 && `Some steps inside ${v.partly.join(', ')} are not marked yet.`}</p>}
    </section>
  )
}

function ValueQuestion({ id, name, left, change }: { id: string; name: string; left: number; change: Change }) {
  const [part, setPart] = useState<string | null>(null)
  const [wrong, setWrong] = useState(false)
  const answer = (time: { value: number; unit: string } | null) => change(() => [{ op: 'update_node', id, changes: { value_time: { time } } }])
  const save = () => { const t = readTime(part ?? '', 'min'); if (t && t.value > 0) answer(t); else setWrong(true) }
  return (
    <span className="fixed-question" role="group" aria-label={`Does ${name} add value?`}>
      <span>Does <strong>{name}</strong> add value, by changing the product in a way the customer wants?</span>
      {part === null ? <>
        <button onClick={() => answer(null)}>Yes</button><button onClick={() => setPart('')}>A part</button><button onClick={() => answer({ value: 0, unit: 'min' })}>No</button>
        {left > 1 && <span className="muted">{left - 1} more after this</span>}
      </> : <>
        <input autoFocus value={part} aria-label={`How much of ${name} adds value?`} placeholder="How much? e.g. 60 min" autoComplete="off" aria-invalid={wrong || undefined}
          onChange={(e) => { setPart(e.target.value); setWrong(false) }}
          onKeyDown={(e) => { if (e.key === 'Enter') save(); if (e.key === 'Escape') { e.stopPropagation(); setPart(null) } }} />
        <button onClick={save}>Save</button><button className="link" onClick={() => setPart(null)}>Back</button>
        {wrong && <span className="field-wrong" role="alert">“{part}” is not a time. Try 30 min, 2 h or 1.5 days.</span>}
      </>}
    </span>
  )
}

/** "All of it" was the answer, but the rule does not say how long. Asked once more, with the
 * person's own note, because the waiting and preparing around an inspection often can change. */
function CheckQuestion({ q, change }: { q: OverviewView['check'][number]; change: Change }) {
  const [part, setPart] = useState<string | null>(null)
  const [wrong, setWrong] = useState(false)
  const answer = (time: { value: number; unit: string }) => change(() => [{ op: 'update_node', id: q.activity_id, changes: { fixed_time: { time, reason: q.reason } } }])
  const save = () => { const t = readTime(part ?? '', 'min'); if (t && t.value > 0) answer(t); else setWrong(true) }
  return (
    <span className="fixed-question" role="group" aria-label={`Does all of ${q.name} have to stay?`}>
      <span><strong>{q.name}</strong> is marked as time that has to stay, all {q.time}. Is that also true for the waiting and preparing in it?{q.note && <> Your note says: “{q.note}”.</>}</span>
      {part === null ? <>
        <button onClick={() => setPart('')}>Only a part has to stay</button><button onClick={() => answer({ value: q.minutes, unit: 'min' })}>Yes, all of it</button>
      </> : <>
        <input autoFocus value={part} aria-label={`How much of ${q.name} has to stay?`} placeholder="How much? e.g. 2.75 h" autoComplete="off" aria-invalid={wrong || undefined}
          onChange={(e) => { setPart(e.target.value); setWrong(false) }}
          onKeyDown={(e) => { if (e.key === 'Enter') save(); if (e.key === 'Escape') { e.stopPropagation(); setPart(null) } }} />
        <button onClick={save}>Save</button><button className="link" onClick={() => setPart(null)}>Back</button>
        {wrong && <span className="field-wrong" role="alert">“{part}” is not a time. Try 30 min, 2 h or 1.5 days.</span>}
      </>}
    </span>
  )
}

function Level({ level, width, from, to, open, selected, onSelect, onOpen }: {
  level: OverviewLevel; width: number; from?: string; to?: string
  open: string | undefined; selected: string | null; onSelect: (id: string) => void; onOpen: (id: string) => void
}) {
  const ends = from !== undefined
  const plan = planOverview(level, width, ends)
  const end = (id: string, name: string, picture: 'start' | 'people') => {
    const at = plan.spots.get(id)!
    return <div className="ov-end" style={{ left: at.x - plan.cell / 2, top: at.y - CELL.centre, width: plan.cell }}><span><Picture name={picture} /></span><p>{name}</p></div>
  }
  return (
    <div className="ov-picture" style={{ height: plan.height }}>
      <svg className="ov-lines" width={width} height={plan.height} aria-hidden="true">
        <defs><marker id="ov-head" viewBox="0 0 8 8" refX="5" refY="4" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 8 4 0 8z" /></marker></defs>
        {plan.lines.map((l) => <path key={l.id} d={l.path} className={l.main ? 'is-main' : ''} markerEnd="url(#ov-head)" />)}
      </svg>
      {ends && end(START, from, 'start')}
      <ol>
        {level.steps.map((s) => (
          <Step key={s.activity_id} s={s} spot={plan.spots.get(s.activity_id)!} cell={plan.cell} selected={selected === s.activity_id} open={open === s.activity_id}
            onSelect={() => onSelect(s.activity_id)} onOpen={() => onOpen(s.activity_id)} />
        ))}
      </ol>
      {ends && end(END, to ?? 'Customer', 'people')}
    </div>
  )
}

export function Overview({ view, start, selected, readOnly, change, onSelect, onMap, onAnalysis }: {
  view: OverviewView
  start: StartView
  selected: string | null
  readOnly: boolean
  change: Change
  onSelect: (id: string) => void
  onMap: () => void
  onAnalysis: () => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(1100)
  // The steps opened, from the outside in.
  const [path, setPath] = useState<string[]>([])
  useLayoutEffect(() => {
    const el = box.current!
    const measure = () => setWidth(el.clientWidth)
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(measure)
    watch.observe(el)
    return () => watch.disconnect()
  }, [])
  const top = view.levels['']
  const names = new Map(Object.values(view.levels).flatMap((l) => l.steps).map((s) => [s.activity_id, s.name]))
  const question = top.steps.filter((s) => s.state === 'asks' && s.time).sort((a, b) => b.size - a.size)
  const [check] = view.check
  const opened = path.filter((id) => view.levels[id])
  const toggle = (depth: number, id: string) => setPath(opened[depth] === id ? opened.slice(0, depth) : [...opened.slice(0, depth), id])
  return (
    <div className="ov" data-testid="overview">
      <div className="ov-inner" ref={box}>
        <header className="ov-head">
          <h2>{view.total ? <>{view.at_least && 'At least '}{view.total} from start to finish</> : top.looped ? 'These steps loop back, so there is no single start and finish' : 'No times are recorded yet'}</h2>
          <p>{start.unsure} {start.time && <button className="link" onClick={onAnalysis}>See why it starts there</button>}</p>
        </header>
        {(start.volume || start.time) && <div className="ov-start"><StartHere {...start} onOpen={(p) => onSelect(p.activity_id)}>{null}</StartHere></div>}
        {view.value && <ValueStrip v={view.value} />}
        {view.parts.length > 1 && (
          <ul className="ov-parts" aria-label="What can change">
            {view.parts.map((p) => <li key={p.kind} className={`is-${p.kind}`} style={{ flexGrow: p.share }}><Picture name={PART[p.kind].picture} /><span><strong>{p.time}</strong> {PART[p.kind].says}</span></li>)}
          </ul>
        )}
        {question.length === 0 && !readOnly && check && (
          <div className="ov-question"><CheckQuestion key={check.activity_id} q={check} change={change} /></div>
        )}
        {question.length === 0 && !check && !readOnly && view.value && view.value.asks.length > 0 && (
          <div className="ov-question is-value"><ValueQuestion key={view.value.asks[0].activity_id} id={view.value.asks[0].activity_id} name={view.value.asks[0].name} left={view.value.asks.length} change={change} /></div>
        )}
        {question.length > 0 && !readOnly && (
          <div className="ov-question">
            <strong>{question[0].name}</strong> <FixedQuestion key={question[0].activity_id} id={question[0].activity_id} name={question[0].name} says={question[0].why!} change={change} />
            {question.length > 1 && <span className="muted">Then {question.length - 1} more to settle.</span>}
          </div>
        )}
        <Level level={top} width={width} from={view.from ?? 'Start'} to={view.to ?? 'Customer'} open={opened[0]} selected={selected} onSelect={onSelect} onOpen={(id) => toggle(0, id)} />
        {view.parts.length > 1 && view.other_route && <p className="ov-route"><OtherRouteNote route={view.other_route} /></p>}
        {opened.map((id, i) => {
          const l = view.levels[id]
          return (
            <section key={id} className="ov-level" aria-label={`Inside ${names.get(id)}`} ref={(el) => { if (el && i === opened.length - 1) el.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' }) }}>
              <header>
                <h3>Inside “{names.get(id)}”</h3>
                <p>
                  {l.total ? <>{l.missing > 0 && 'At least '}{l.total} for one to go through these steps. </> : 'No times are recorded on these steps yet. '}
                  {l.gap && <>The whole is recorded as {l.whole}: {l.gap} is not in any of them. </>}
                  {l.missing > 0 && l.total && <>{l.missing} {l.missing === 1 ? 'has' : 'have'} no time yet. </>}
                </p>
                <button onClick={() => setPath(opened.slice(0, i))}>Close</button>
              </header>
              <Level level={l} width={width - 34} open={opened[i + 1]} selected={selected} onSelect={onSelect} onOpen={(k) => toggle(i + 1, k)} />
            </section>
          )
        })}
        <p className="ov-note">
          The bigger the circle, the longer the step; very small ones are drawn larger so that you can see them.
          {top.steps.some((s) => !s.main) && !top.looped && ' Thin lines and lighter steps run alongside the longest route.'}
          {' '}Systems, waits between steps and quality are on the <button className="link" onClick={onMap}>detailed map</button>.
        </p>
      </div>
    </div>
  )
}
