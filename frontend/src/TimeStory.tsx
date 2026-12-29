// Where the time goes: the first thing a map shows. One row per step, placed along the whole
// time from start to finish. Every number, position and width comes from the server.

import { useState } from 'react'

import type { Bundle, FlowView, InsideView, Operation, StartPoint, Target, TimeRow, TimeStoryView } from './api'
import { TargetList, topTargets } from './Company'
import { saveTime } from './edits'
import { FixedQuestion } from './FixedQuestion'
import { InsideFlow } from './InsideFlow'
import { MissingTime } from './MissingTime'

function Headline({ story, volume }: { story: TimeStoryView; volume: StartPoint | null }) {
  if (story.state === 'unknown') {
    return (
      <>
        <h2>No times are recorded yet</h2>
        <p className="lede">Type how long each step takes below, and this page shows where the time goes. A rough guess is a fine start.</p>
      </>
    )
  }
  const b = story.biggest
  return (
    <>
      <h2>
        {story.total && <>{story.at_least ? 'At least ' : ''}{story.total} from start to finish. </>}
        {b && <span className="story-biggest">{b.name} takes {b.lead_time} of it{story.at_least ? '' : `, ${b.share_display}`}.</span>}
        {story.state === 'looped' && 'These steps loop back on themselves, so they have no single start and finish.'}
      </h2>
      <p className="lede">
        {story.at_least && <>{story.missing} {story.missing === 1 ? 'step has' : 'steps have'} no time yet, so the real total is longer. </>}
        {(story.fixed || story.unsettled || story.value) && <>{[story.fixed && `${story.fixed} has to stay`, story.unsettled && `${story.unsettled} is still to settle`, story.value && `${story.value} adds value`, story.open && `${story.open} can change`].filter(Boolean).join('; ')}. </>}
        {story.gain && <>The most to gain is in <strong>{story.gain.name}</strong>, where {story.gain.open} can change. </>}
        {volume && <>To get more through, start with <strong>{volume.name}</strong>. </>}
        {story.top_three_share && !story.at_least && !story.fixed && !story.unsettled && <>The three longest steps make up {story.top_three_share} of the time. </>}
        {story.working && <>Someone is working for {story.working} of it. The other {story.waiting} is waiting. </>}
      </p>
    </>
  )
}

function Row({ row, inside, selected: chosen, readOnly, onSelect, onTime, onInnerTime, change }: {
  row: TimeRow
  inside?: InsideView
  selected: string | null
  readOnly: boolean
  onSelect: (id: string) => void
  onTime: (id: string, text: string) => Promise<string | null>
  onInnerTime: (id: string, text: string) => Promise<string | null>
  change: (make: (b: Bundle) => Operation[]) => Promise<boolean>
}) {
  const [open, setOpen] = useState(false)
  const selected = chosen === row.activity_id
  const missing = row.weight === 'missing'
  return (
    <li className={`story-row story-${row.weight} ${row.other_route ? 'story-other' : ''} ${selected ? 'selected' : ''}`} data-testid="story-row">
      <button className="story-name" aria-pressed={selected} onClick={() => onSelect(row.activity_id)} title="Show the details of this step">
        <strong>{row.name || 'Unnamed step'}</strong>
        <span>{row.team}{row.other_route && `${row.team ? ', ' : ''}on another route`}</span>
      </button>
      {missing ? (
        <div className="story-track">
          {readOnly ? <span className="muted">No time recorded</span> : <MissingTime id={row.activity_id} name={row.name} onTime={onTime} />}
        </div>
      ) : (
        <div className="story-track" aria-hidden="true" onClick={() => onSelect(row.activity_id)}>
          <span className={`story-bar ${row.working === null ? 'unsplit' : ''}`} style={{ left: `${row.start}%`, width: `${row.width}%` }}>
            {row.fixed && row.fixed.share > 0 && <b style={{ width: `${row.fixed.share}%` }} />}
            {row.working !== null && <i style={{ width: `${row.working}%` }} />}
          </span>
        </div>
      )}
      <div className="story-time">
        {!missing && <strong>{row.lead_time}</strong>}
        {row.share_display && <span>{row.share_display}</span>}
      </div>
      {row.fixed && (
        <p className="story-more">
          {row.fixed.whole ? 'Has to stay' : `${row.fixed.display} of this has to stay`}{row.fixed.reason && `: ${row.fixed.reason}`}
          {row.fixed.inside.length > 0 && <span className="muted"> (from {row.fixed.inside.join(', ')}, inside)</span>}
        </p>
      )}
      {row.ask_fixed && !missing && (
        <div className="story-more">
          {readOnly ? <>Your charter says “{row.ask_fixed}”.</> : <FixedQuestion id={row.activity_id} name={row.name} says={row.ask_fixed} change={change} />}
        </div>
      )}
      {inside && (
        <div className="story-more">
          <button className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? 'Hide' : 'Show'} the {inside.steps.length === 1 ? 'step' : `${inside.steps.length} steps`} inside
          </button>
        </div>
      )}
      {inside && open && <InsideFlow inside={inside} selected={chosen} readOnly={readOnly} onSelect={onSelect} onTime={onInnerTime} />}
    </li>
  )
}

export function TimeStory({ bundle, selected, readOnly, change, onSelect, onShowOnMap, onTable, onAnalysis, onImprove, onCompare }: {
  bundle: Bundle
  selected: string | null
  readOnly: boolean
  change: (make: (b: Bundle) => Operation[]) => Promise<boolean>
  onSelect: (id: string) => void
  onShowOnMap: (id: string) => void
  onTable: () => void
  onAnalysis: () => void
  onImprove?: () => void
  onCompare?: () => void
}) {
  const story = bundle.views.conventional_map.time_story
  const inside = new Map(bundle.views.insights.inside.map((i) => [i.activity_id, i]))
  const setTime = (column: 'lead_time' | 'process_time') => (id: string, text: string) => saveTime(change, id, column, text)
  // The bars already show the delays, and the empty rows the missing times.
  const others = bundle.targets.filter((t) => t.category !== 'delay' && t.category !== 'data')
  const open = (t: Target) => { if (t.entity_ids[0]) onShowOnMap(t.entity_ids[0]) }
  const first = topTargets(others)
  return (
    <div className="story" data-testid="time-story">
      <header className="story-head"><Headline story={story} volume={bundle.views.start.volume} /></header>

      <section aria-label="Where the time goes">
        <ul className="story-key">
          <li className="is-waiting">Waiting</li>
          <li className="is-working">Hands-on work</li>
          {story.rows.some((r) => r.fixed) && <li className="is-fixed">Has to stay</li>}
          {story.rows.some((r) => r.weight !== 'missing' && r.working === null) && <li className="is-unsplit">Not recorded how much is work</li>}
        </ul>
        <ol className="story-rows">
          {story.rows.map((r) => (
            <Row key={r.activity_id} row={r} inside={inside.get(r.activity_id)} selected={selected} readOnly={readOnly} onSelect={onSelect}
              onTime={setTime('lead_time')} onInnerTime={setTime('process_time')} change={change} />
          ))}
        </ol>
        <p className="muted story-notes">
          {story.state === 'value' && 'Read it left to right: each bar starts when the step before it is done. '}
          {story.versus_end_to_end} {story.calendar_note}
        </p>
        <div className="story-actions">
          {bundle.views.insights.levers.length > 0 && <button className="primary" onClick={onAnalysis}>See what would help most</button>}
          {!readOnly && <button onClick={onTable}>Edit all the figures in a table</button>}
        </div>
      </section>

      {first.length > 0 && (
        <section aria-label="Other places to look" className="story-look">
          <h2>What else to look at</h2>
          <TargetList targets={first} showStream={false} onOpen={open} />
          {others.length > first.length && (
            <details><summary>Show all {others.length}</summary><TargetList targets={others} showStream={false} onOpen={open} /></details>
          )}
        </section>
      )}

      {(onImprove || onCompare) && (
        <section className="story-next">
          <h2>{onCompare ? 'Compare it with today' : 'Make it better'}</h2>
          <p>{onCompare ? 'See what changed, and how much time it saves.' : 'Start a copy to redesign. This map stays as it is, and the two can be compared.'}</p>
          {onImprove && <button className="primary" onClick={onImprove}>Design the improved version</button>}
          {onCompare && <button className="primary" onClick={onCompare}>See before and after</button>}
        </section>
      )}
    </div>
  )
}

/** The same answer in one line, under the drawing and the table. */
export function TimeLine({ story, flows, onOpen, onSelect }: { story: TimeStoryView; flows?: FlowView[]; onOpen: () => void; onSelect: (id: string) => void }) {
  if (story.state === 'empty') return null
  const b = story.biggest
  return (
    <section className="time-line" aria-label="Time in short" data-testid="time-line">
      <p>
        {story.total ? <><strong>{story.at_least ? 'At least ' : ''}{story.total}</strong> from start to finish. </> : 'No total yet. '}
        {b && <>Longest: <button className="link" onClick={() => onSelect(b.activity_id)}>{b.name}</button>, {b.lead_time}. </>}
        {story.missing ? <span className="muted">{story.missing} {story.missing === 1 ? 'step has' : 'steps have'} no time yet.</span> : null}
      </p>
      {flows && flows.length > 0 && (
        <ul className="line-key" aria-label="What the lines mean">
          {flows.some((f) => f.type !== 'InformationFlow') && <li className="is-work">Work moves on</li>}
          {flows.some((f) => f.type === 'InformationFlow' && f.medium !== 'Electronic') && <li className="is-info">Information</li>}
          {flows.some((f) => f.type === 'InformationFlow' && f.medium === 'Electronic') && <li className="is-electronic">Sent electronically</li>}
        </ul>
      )}
      <button className="link" onClick={onOpen}>See where the time goes</button>
    </section>
  )
}
