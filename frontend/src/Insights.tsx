// The Analysis tab: what can be done about the time, for the person who runs the chain.
// Every figure and width comes from the server.

import type { ReactNode } from 'react'

import type { Bundle, Operation } from './api'
import { FixedQuestion } from './FixedQuestion'

function Bar({ width, kind = '', fixed = 0 }: { width: number; kind?: string; fixed?: number }) {
  return (
    <span className="insight-track" aria-hidden="true">
      <span className={`insight-bar ${kind}`} style={{ width: `${width}%` }}>{fixed > 0 && <i style={{ width: `${fixed}%` }} />}</span>
    </span>
  )
}

function Line({ name, note, width, kind, fixed, value, sub, onClick }: {
  name: string; note?: ReactNode; width: number; kind?: string; fixed?: number; value: string; sub?: string; onClick?: () => void
}) {
  return (
    <li className="insight-line">
      {onClick ? <button className="story-name" onClick={onClick} title="Show this step on the map"><strong>{name}</strong>{note && <span>{note}</span>}</button>
        : <span className="story-name"><strong>{name}</strong>{note && <span>{note}</span>}</span>}
      <Bar width={width} kind={kind} fixed={fixed} />
      <span className="story-time"><strong>{value}</strong>{sub && <span>{sub}</span>}</span>
    </li>
  )
}

export function Insights({ bundle, readOnly, change, onShow }: {
  bundle: Bundle
  readOnly: boolean
  change: (make: (b: Bundle) => Operation[]) => Promise<boolean>
  onShow: (id: string) => void
}) {
  const v = bundle.views.insights
  const story = bundle.views.conventional_map.time_story
  const [best] = v.levers
  const { volume, unsure } = bundle.views.start
  const [question] = v.to_settle
  const onAverage = v.average ? ' on average' : ''
  return (
    <div className="story insights" data-testid="insights">
      <header className="story-head">
        {question && !readOnly ? (
          <>
            <h2>First, one question about {question.name}</h2>
            <div className="lede"><FixedQuestion key={question.activity_id} id={question.activity_id} name={question.name} says={question.says} change={change} /></div>
            <p className="lede">It takes {question.time}. Until you answer, it is left out of what follows.</p>
          </>
        ) : best ? (
          <>
            <h2>To be faster, start with {best.name}. <span className="story-biggest">Halving what can change there saves {best.saves}{onAverage}.</span></h2>
            {volume && <p className="lede"><strong>To get more through, start with {volume.name}.</strong> {volume.says}</p>}
            <p className="lede">
              {story.fixed && <>{story.fixed} of the time has to stay, so it is left out here. </>}{story.value && <>So is {story.value} that adds value. </>}
              {v.together && <>Doing the same for the {v.together.count === 2 ? 'two' : 'three'} best steps brings {v.at_least && 'at least '}{v.total}{onAverage} down to {v.together.after}, {v.together.share_display} less.</>}
              {unsure && <> {unsure}</>}
            </p>
          </>
        ) : (
          <>
            <h2>{v.total ? 'No single step shortens the whole' : 'Not enough times to compare yet'}</h2>
            <p className="lede">{v.total ? 'All the time on the longest route has to stay, or another route is just as long.' : 'Type how long the steps take on the Time tab, and this page shows which ones matter most.'}</p>
          </>
        )}
      </header>

      {v.levers.length > 0 && (
        <section aria-label="What would help most">
          <h3>What would help most</h3>
          <p className="muted">If half of the time that can change were taken out of one step, from start to finish you would save{onAverage}:{v.average && ' Items take different routes, so each saving counts for the share that goes that way.'}</p>
          <ol className="insight-lines">
            {v.levers.map((l) => (
              <Line key={l.activity_id} name={l.name} width={l.width} value={l.saves} sub={`${l.share_display} less`} onClick={() => onShow(l.activity_id)}
                note={<>{l.open} can change{l.limited && (v.average ? '; not every item gains the full half' : '; another route then takes over')}</>} />
            ))}
          </ol>
          {v.no_effect && v.no_effect.length > 0 && (
            <p className="muted">Shortening {v.no_effect.map((s) => s.name).join(' or ')} alone does not shorten the whole: another route takes longer.</p>
          )}
          {v.to_settle.length > 0 && <p className="muted">Not offered, because your charter may protect {v.to_settle.length === 1 ? 'it' : 'them'}: {v.to_settle.map((s) => s.name).join('; ')}.</p>}
        </section>
      )}

      <div className="insight-pair">
        {v.groups.map((g) => (
          <section key={g.title} aria-label={g.title}>
            <h3>{g.title === 'By team' ? 'Whose time it is' : 'Where the time is spent'}</h3>
            <ol className="insight-lines">
              {g.rows.map((r) => (
                <Line key={r.name} name={r.name} width={r.width} kind="plain" fixed={r.fixed} value={r.time} sub={r.share_display}
                  note={r.fixed_display && `${r.fixed_display} has to stay`} />
              ))}
            </ol>
          </section>
        ))}

        {v.capacity.length > 0 && (
          <section aria-label="How full it is">
            <h3>How full it is</h3>
            <p className="muted">The work reaching a step, against the most it can do.</p>
            <ol className="insight-lines">
              {v.capacity.map((c) => (
                <Line key={c.activity_id} name={c.name} width={c.width} kind={c.state} value={c.display} onClick={() => onShow(c.activity_id)}
                  note={c.state === 'over' ? 'more work than it can do' : c.state === 'near' ? 'nearly full' : 'has room'} />
              ))}
            </ol>
          </section>
        )}

        {v.waits.length > 0 && (
          <section aria-label="Waiting between steps">
            <h3>Waiting between steps</h3>
            <p className="muted">Recorded on the lines of the map. It is not added to the total.</p>
            <ol className="insight-lines">
              {v.waits.map((w) => <Line key={w.edge_id} name={w.to} note={w.stays ? `after ${w.from}; it has to stay` : `after ${w.from}`} fixed={w.stays ? 100 : 0} width={w.width} value={w.time} />)}
            </ol>
          </section>
        )}

        {v.evidence.length > 0 && (
          <section aria-label="How sure the numbers are">
            <h3>How sure the numbers are</h3>
            <p className="muted">Where the times on the longest route came from. Measure the assumed ones first.</p>
            <ol className="insight-lines">
              {v.evidence.map((e) => <Line key={e.source} name={e.name} width={e.width} kind={e.source === 'Assumption' ? 'unsure' : 'plain'} value={e.share_display} />)}
            </ol>
          </section>
        )}
      </div>
      <div><p className="muted story-notes">Worked out from the times on the map. It does not say how to make a step shorter, or whether half is possible.</p></div>
    </div>
  )
}
