// The map as a short talk: one simple picture and one sentence per slide. Every number is a
// round one worked out by the server; this file draws them.

import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'

import { api, type Bundle, type Comparison, type StartView, type Talk } from './api'
import { PART, Picture, pictureFor } from './Pictures'
import { OtherRouteNote } from './StartHere'
import { ROAD, placeStops } from './road'

const list = (names: string[]) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`
const cq = (n: number) => `${n / ROAD.width * 100}cqw`

function Slide({ title, children, note }: { title: ReactNode; children: ReactNode; note?: ReactNode }) {
  return (
    <section className="slide">
      <h2 tabIndex={-1}>{title}</h2>
      <div className="slide-figure">{children}</div>
      <p className="slide-note">{note}</p>
    </section>
  )
}

/** How long the parcel takes over the whole road, in seconds. */
const TRIP = 10

function Journey({ talk }: { talk: Talk }) {
  const [trip, setTrip] = useState(0)
  const places = placeStops(talk.stops.map((s) => s.share))
  const tallest = Math.max(...places.map((p) => p.size))
  return (
    <Slide title={<>{talk.at_least && 'At least '}<em>{talk.total}</em> from start to finish</>}
      note={<>
        The bigger the circle, the longer it takes.{places.some((p) => p.drawnLarger) && ' The smallest are drawn larger than they are, so that you can see them.'}
        {talk.beside.length > 0 && ` Not shown, because ${talk.beside.length === 1 ? 'it runs' : 'they run'} alongside: ${list(talk.beside)}.`}
        {talk.missing.length > 0 && ` No time recorded yet: ${list(talk.missing)}.`}
        {' '}<button className="link slide-replay" onClick={() => setTrip(trip + 1)}>Play it again</button>
      </>}>
      <div className="journey" key={trip} data-testid="journey" style={{ '--half': cq(tallest / 2) } as CSSProperties}>
        <div className="journey-road" aria-hidden="true" />
        <div className="journey-end is-start"><Picture name="start" /><span>{talk.from ?? 'Start'}</span></div>
        <ol>
          {talk.stops.map((s, i) => {
            const p = places[i]
            const when = { '--from': `${s.start / 100 * TRIP + 0.3}s`, '--for': `${s.share / 100 * TRIP}s` } as CSSProperties
            return (
              <li key={s.activity_id} className={`${p.above ? 'is-above' : 'is-below'} ${s.activity_id === talk.biggest.activity_id ? 'is-biggest' : ''}`}
                title={s.steps.join(', ')} style={{ left: cq(p.x), ...when }}>
                <span className="stop" style={{ width: cq(p.size), height: cq(p.size) }}>
                  <svg className="stop-ring" viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="47" pathLength="100" /></svg>
                  <Picture name={s.steps.length > 1 ? 'work' : pictureFor(s.name, s.kind)} />
                </span>
                <span className="stop-lead" aria-hidden="true" />
                <span className="stop-label" style={{ width: cq(p.label) }}><strong>{s.time ?? 'no time yet'}</strong> <span>{s.name}</span></span>
              </li>
            )
          })}
        </ol>
        <div className="journey-end is-finish"><Picture name="people" /><span>{talk.to ?? 'Customer'}</span></div>
      </div>
    </Slide>
  )
}

function Hundred({ talk }: { talk: Talk }) {
  const cells = talk.squares.flatMap((s, k) => Array.from({ length: s.count }, () => s.activity_id ? k : 3))
  return (
    <Slide title={<>If the whole time were 100 squares, <em>{talk.biggest.count}</em> would be “{talk.biggest.name}”</>}
      note={<>Each square is the same amount of time.{talk.at_least && ' Steps without a time are not counted.'}</>}>
      <div className="hundred">
        <div className="hundred-grid" role="img" aria-label={talk.squares.map((s) => `${s.name}: ${s.count} of 100`).join('; ')}>
          {cells.map((k, i) => <i key={i} className={`part-${k}`} style={{ animationDelay: `${i * 12}ms` }} />)}
        </div>
        <ul>
          {talk.squares.map((s, k) => (
            <li key={s.name}>
              <span className={`hundred-mark part-${s.activity_id ? k : 3}`}>{s.kind && <Picture name={pictureFor(s.name, s.kind)} />}</span>
              <strong>{s.count || 'under 1'}</strong>
              <span>{s.name}<small>{s.time}</small></span>
            </li>
          ))}
        </ul>
      </div>
    </Slide>
  )
}

function Hands({ talk }: { talk: Talk }) {
  const h = talk.hands!
  return (
    <Slide title={h.none ? <>No hands-on work is recorded in all of that time</> : <>Someone is working on it for <em>{h.work}</em></>}
      note={h.side < 1 && !h.none ? 'The dot is drawn larger than it is. To the same scale you could not see it.' : 'The two areas are to the same scale. Waiting is not always waste: some of it may have to be there.'}>
      <div className="hands">
        <div className="hands-all" role="img" aria-label={`${h.work} of hands-on work, ${h.rest} without`}>
          {!h.none && <i style={{ width: `max(${h.side}%, 0.9cqw)` }} />}
        </div>
        <ul>
          <li><span className="hands-mark is-work" /><strong>{h.none ? 'none' : h.work}</strong><span>hands-on work</span></li>
          <li><span className="hands-mark" /><strong>{h.rest}</strong><span>waiting, stored or on the move</span></li>
        </ul>
      </div>
    </Slide>
  )
}

function Stays({ talk }: { talk: Talk }) {
  const s = talk.stays!
  const open = s.parts.find((p) => p.kind === 'open')
  return (
    <Slide title={open ? <><em>{open.time}</em> {talk.at_least ? 'or more ' : ''}can change</> : 'Nothing is open to change yet'}
      note={<><OtherRouteNote route={talk.other_route} />{s.asks.length > 0 && ` Still to settle: your charter may protect ${s.asks.map((a) => `“${a}”`).join(' and ')}. Until that is answered, it is not counted as time that can change.`}</>}>
      <div className="stays">
        {s.parts.map((p) => (
          <div key={p.kind} className={`stays-part is-${p.kind}`} style={{ flexGrow: p.share }}>
            <Picture name={PART[p.kind].picture} /><strong>{p.time}</strong><span>{PART[p.kind].says}</span>
          </div>
        ))}
      </div>
      <ul className="stays-why">
        {s.steps.map((x) => <li key={x.activity_id}><Picture name={pictureFor(x.name, x.kind)} /><span><strong>{x.name}</strong>{x.reason && <>: {x.reason}</>}</span></li>)}
      </ul>
    </Slide>
  )
}

function WhatIf({ talk }: { talk: Talk }) {
  const { options, results, before, average } = talk.what_if!
  const [chosen, setChosen] = useState<string[]>([])
  const now = results[[...chosen].sort().join('+')]
  const turn = (id: string) => setChosen((c) => c.includes(id) ? c.filter((x) => x !== id) : [...c, id])
  return (
    <Slide title={now.saves ? <>That would save <em>{now.saves}</em></> : <>What if we took out half?</>}
      note={<>Half is a way to compare the steps, not a promise. {average ? `Items take different routes, so this is the average over them; the longest route takes ${talk.total}.` : now.limited && 'Another route is now the longest, so part of the gain does not show.'}{talk.stays && ' Time that has to stay, or may have to, is not offered.'} Nor is work that adds value.</>}>
      <div className="whatif">
        <div className="whatif-bars">
          <div><span>Today{average && ', on average'}{talk.at_least && ', at least'}</span><b style={{ width: '100%' }} /><strong>{before}</strong></div>
          <div className="is-after"><span>What if</span><b><i style={{ width: `${now.width}%` }} /></b><strong aria-live="polite">{now.after}</strong></div>
        </div>
        <p>Pick a step, to take out half of its time that can change:</p>
        <ul>
          {options.map((o) => (
            <li key={o.activity_id}>
              <button aria-pressed={chosen.includes(o.activity_id)} onClick={() => turn(o.activity_id)}>
                <Picture name={pictureFor(o.name, o.kind)} />
                <strong>{o.name}</strong>
                <span>saves {o.saves} on its own</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </Slide>
  )
}

/** What limits how much gets through: the load of the fullest step beside what it can take. */
function Volume({ v }: { v: NonNullable<StartView['volume']> }) {
  return (
    <Slide title={<>To get more through, start with <em>{v.name}</em></>} note={v.says}>
      <div className="whatif volume">
        <div className="whatif-bars">
          {v.bars!.map((b, i) => (
            <div key={b.label} className={i === v.bars!.length - 1 ? 'is-after' : ''}><span>{b.label}</span><b><i className={i === v.bars!.length - 1 ? '' : 'is-today'} style={{ width: `${b.width}%` }} /></b><strong>{b.amount}</strong></div>
          ))}
        </div>
      </div>
    </Slide>
  )
}

function BeforeAfter({ c }: { c: Comparison }) {
  const [before, after] = c.said!
  return (
    <Slide title={<>From {before} to <em>{after}</em></>} note={<>The second one is a plan: its times are what is intended, not what has been measured.{c.doubts?.map((d) => <strong key={d}> {d}</strong>)}</>}>
      <div className="whatif versus">
        <div className="whatif-bars">
          <div><span>Today</span><b><i className="is-today" style={{ width: `${c.before_bar!.scale}%` }} /></b><strong>{before}</strong></div>
          <div className="is-after"><span>Improved</span><b><i style={{ width: `${c.after_bar!.scale}%` }} /></b><strong>{after}</strong></div>
        </div>
        <p className="versus-change">{c.said_change}</p>
      </div>
    </Slide>
  )
}

function Remember({ talk, start }: { talk: Talk; start: StartView }) {
  const best = talk.what_if?.options[0]
  return (
    <Slide title="What to remember">
      <ol className="remember">
        <li><Picture name="clock" /><p>It takes {talk.at_least && 'at least '}<strong>{talk.total}</strong> from start to finish.</p></li>
        {/* It has a slide of its own; with both answers there is no room for it here. */}
        {!start.volume && <li><Picture name={pictureFor(talk.biggest.name, talk.biggest.kind)} /><p>The longest step is <strong>{talk.biggest.name}</strong>, {talk.biggest.time}.{talk.biggest.whole_stays && ' It has to stay.'}</p></li>}
        {start.volume && <li><Picture name="people" /><p>To get more through, start with <strong>{start.volume.name}</strong>.</p></li>}
        {best && <li><Picture name="open" /><p>To be faster, start with <strong>{best.name}</strong>. Taking out half of what can change there saves {best.saves}{talk.what_if!.average && ' on average'}.</p></li>}
        {talk.settle && <li><Picture name="ask" /><p>Settle one question: does the time in <strong>{talk.settle.name}</strong> have to stay?</p></li>}
        {talk.guessed > 0 && <li><Picture name="measure" /><p>{talk.guessed === 100 ? <>These times are <strong>estimates</strong>.</> : <><strong>{talk.guessed} in every 100</strong> parts of this time are estimates.</>} Measure the big ones before deciding.</p></li>}
      </ol>
    </Slide>
  )
}

export function Present({ bundle, title, compareId, onClose }: { bundle: Bundle; title: string; compareId: string | null; onClose: () => void }) {
  const talk = bundle.views.presentation
  const root = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState(0)
  const [pair, setPair] = useState<Comparison | null>(null)
  const [full, setFull] = useState(false)

  useEffect(() => {
    let live = true
    // Without the other map there is simply no such slide.
    if (compareId) api.comparison(compareId).then((c) => { if (live && c.state === 'value' && c.said?.every(Boolean)) setPair(c) }).catch(() => {})
    return () => { live = false }
  }, [compareId])

  const slides: { name: string; show: ReactNode }[] = []
  if (talk.state === 'value') {
    slides.push({ name: 'The journey', show: <Journey talk={talk} /> })
    slides.push({ name: 'A hundred squares', show: <Hundred talk={talk} /> })
    if (talk.hands) slides.push({ name: 'Hands-on work', show: <Hands talk={talk} /> })
    if (talk.stays) slides.push({ name: 'What has to stay', show: <Stays talk={talk} /> })
    if (bundle.views.start.volume) slides.push({ name: 'How much gets through', show: <Volume v={bundle.views.start.volume} /> })
    if (talk.what_if) slides.push({ name: 'What if', show: <WhatIf talk={talk} /> })
    if (pair) slides.push({ name: 'Before and after', show: <BeforeAfter c={pair} /> })
    slides.push({ name: 'What to remember', show: <Remember talk={talk} start={bundle.views.start} /> })
  }
  const last = slides.length - 1
  const go = useCallback((n: number) => setAt(Math.max(0, Math.min(last, n))), [last])
  const toggleFull = useCallback(() => {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
    else root.current?.requestFullscreen?.().catch(() => {})
  }, [])

  // Each new slide is read out, and the arrow keys work from anywhere on it.
  useEffect(() => { root.current?.querySelector<HTMLElement>('.slide h2')?.focus() }, [at])
  useEffect(() => {
    const onFull = () => setFull(document.fullscreenElement !== null)
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const onButton = (e.target as HTMLElement).tagName === 'BUTTON'
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight' || e.key === 'PageDown' || (e.key === ' ' && !onButton)) go(at + 1)
      else if (e.key === 'ArrowLeft' || e.key === 'PageUp') go(at - 1)
      else if (e.key === 'Home') go(0)
      else if (e.key === 'End') go(last)
      else if (e.key.toLowerCase() === 'f') toggleFull()
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    document.addEventListener('fullscreenchange', onFull)
    return () => { window.removeEventListener('keydown', onKey); document.removeEventListener('fullscreenchange', onFull) }
  }, [at, last, go, onClose, toggleFull])
  useEffect(() => () => { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}) }, [])

  return (
    <div className="present" role="dialog" aria-modal="true" aria-label={`Presentation of ${title}`} ref={root} data-testid="present">
      <div className="present-stage" key={slides[at]?.name}>{slides[at]?.show}</div>
      <footer className="present-bar">
        <span className="present-title">{title}</span>
        <button onClick={() => go(at - 1)} disabled={at === 0}>Back</button>
        <span className="present-dots">
          {slides.map((s, i) => <button key={s.name} aria-label={`${s.name}, slide ${i + 1} of ${slides.length}`} title={s.name} aria-current={i === at ? 'step' : undefined} onClick={() => go(i)} />)}
        </span>
        <button className="primary" onClick={() => go(at + 1)} disabled={at === last}>Next</button>
        <span className="present-tools">
          <button onClick={toggleFull} title="Full screen (F)">{full ? 'Leave full screen' : 'Full screen'}</button>
          <button onClick={onClose} title="Close (Escape)">Close</button>
        </span>
      </footer>
    </div>
  )
}
