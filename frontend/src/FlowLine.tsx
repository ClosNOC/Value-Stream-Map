// A line between two boxes: what waits on it, and a "+" to put a step there.

import { BaseEdge, EdgeLabelRenderer, getSmoothStepPath, type EdgeProps } from '@xyflow/react'
import { useContext } from 'react'

import { CanvasActions } from './nodes'
import { arrowOf, pathOf, type Route } from './route'

export function FlowLine(props: EdgeProps) {
  const { insertOn, select, nameOf } = useContext(CanvasActions)
  const { parts, canInsert, route, kind } = props.data as { parts: string[]; canInsert: boolean; route?: Route; kind: string }
  // Until the boxes have been measured there is no route yet.
  const [plain, x, y] = getSmoothStepPath(props)
  const arrow = route && (kind === 'work' ? arrowOf(route.points, 13, 5) : arrowOf(route.points, 10, 3.8))
  const path = arrow ? pathOf(arrow.line) : plain
  const at = route?.at ?? { x, y }
  const between = `${nameOf(props.source)} and ${nameOf(props.target)}`
  return (
    <>
      {route && route.over.length > 0 && <path className="line-halo" d={route.over.map(([a, b]) => `M${a.x},${a.y}L${b.x},${b.y}`).join('')} />}
      <BaseEdge id={props.id} path={path} style={props.style} interactionWidth={24} />
      {arrow && <path className="line-head" d={arrow.head} style={{ fill: props.style?.stroke }} />}
      <EdgeLabelRenderer>
        {parts.length > 0 && route?.label && (
          <button className="line-label nodrag nopan" onClick={() => select(props.id)} title={`Between ${between}`}
            style={{ transform: `translate(${route.label.x}px, ${route.label.y}px)` }}>
            {parts.map((p) => <span key={p}>{p}</span>)}
          </button>
        )}
        {insertOn && canInsert && (
          <button className="line-insert nodrag nopan" onClick={() => insertOn(props.id)}
            aria-label={`Insert a step between ${between}`} title="Insert a step here"
            style={{ transform: `translate(-50%, -50%) translate(${at.x}px, ${at.y}px)` }}>
            <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M6 1.5v9M1.5 6h9" /></svg>
          </button>
        )}
      </EdgeLabelRenderer>
    </>
  )
}
