// Where to start, in two lines: what limits the volume, and what would make it faster.
// The same words on every screen; they come from the server.

import type { ReactNode } from 'react'

import type { OtherRoute, StartPoint } from './api'

/** The split of the time is of the longest route. This says what is different for the other items. */
export function OtherRouteNote({ route }: { route?: OtherRoute | null }) {
  if (!route) return null
  return <>This is the longest route. {route.share} of the items go through {route.names.join(' and ')} instead: {route.total}, of which {route.open} can change.</>
}

export function StartHere({ volume, time, unsure, onOpen, children }: {
  volume: StartPoint | null; time: StartPoint | null; unsure?: string | null; onOpen: (p: StartPoint) => void; children?: ReactNode
}) {
  if (!volume && !time) return null
  const line = (label: string, p: StartPoint) => (
    <li><span className="start-goal">{label}</span><span><button className="link" onClick={() => onOpen(p)}>{p.name}</button>{p.stream && <span className="muted"> in {p.stream}</span>}<br /> {p.says}</span></li>
  )
  const doubt = unsure ?? time?.unsure
  return (
    <div className="start-lines" data-testid="start-here">
      <ul>
        {volume && line('To get more through', volume)}
        {time && line('To be faster', time)}
      </ul>
      {children !== undefined ? children : (doubt && <p className="muted">{doubt}</p>)}
    </div>
  )
}
