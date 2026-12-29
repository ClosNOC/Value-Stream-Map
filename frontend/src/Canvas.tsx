// The interactive canvas. It renders a projection and
// turns gestures into operations. Positions are view state, never model data.

import {
  Background, ConnectionMode, Controls, MiniMap, Panel, ReactFlow, ReactFlowProvider, useNodesInitialized, useNodesState,
  useReactFlow,
  type Connection, type Edge as FlowEdge, type Node as FlowNode,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState, type DragEvent, type RefObject } from 'react'

import type { Bundle, FlowType, NodeType, Operation, ViewState } from './api'
import { newId } from './api'
import { FlowLine } from './FlowLine'
import { SIZE, boxesOf, build, linesOf, positionKey, type Mode, type NodeData } from './layout'
import { CanvasActions, nodeTypes } from './nodes'
import { routeAll } from './route'

interface Props {
  bundle: Bundle
  mode: Mode
  scope: string | null
  viewState: ViewState
  selected: string | null
  flowType: FlowType
  readOnly: boolean
  apply: (ops: Operation[]) => Promise<boolean>
  select: (id: string | null) => void
  open: (id: string) => void
  setViewState: (next: ViewState) => void
  /** Raised to frame the map again: around one element when focus names it. */
  fitSignal: number
  focus: string | null
  /** Given while the map is being edited: puts a step on a line. */
  insertOn?: (edgeId: string) => void
  /** Where the user was looking, so that today's map and the improved one open on the same spot. */
  looking: RefObject<Looking | null>
}

export interface Looking {
  at: { x: number; y: number; zoom: number }
  place: string
  /** Set when another version should open on this spot. */
  keepFor?: string
  signal?: number
}

const edgeTypes = { flow: FlowLine }

/** The smallest zoom at which the text in the boxes is still comfortable to read. */
const READABLE = 0.9
type Size = 'readable' | 'whole'

export const DRAG_TYPE = 'application/vsm-node-type'

export function nodeFor(type: NodeType, bundle: Bundle, scope: string | null, stepKind?: string): { id: string; ops: Operation[] } {
  const id = newId(type === 'Activity' ? 'a' : 'n')
  const names: Record<NodeType, string> = {
    Activity: 'New activity', Customer: 'Customer', ExternalParty: 'External party',
    InformationSystem: 'System', Annotation: 'Note',
  }
  if (type === 'Activity' && scope) {
    const parent = bundle.graph.nodes?.find((n) => n.id === scope) as { level?: number } | undefined
    return { id, ops: [
      { op: 'add_node', node: { id, type, name: 'New step', level: (parent?.level ?? 1) + 1 } },
      { op: 'add_edge', edge: { id: newId('c'), type: 'Contains', source: scope, target: id } },
    ] }
  }
  if (type === 'Activity' && stepKind && stepKind !== 'Work') {
    return { id, ops: [{ op: 'add_node', node: { id, type, name: stepKind === 'Stock' ? 'New stock' : 'New transport', step_kind: stepKind } }] }
  }
  return { id, ops: [{ op: 'add_node', node: { id, type, name: names[type] } }] }
}

function Inner(props: Props & { box: RefObject<HTMLDivElement | null> }) {
  const { bundle, mode, scope, viewState, selected, readOnly } = props
  const flow = useReactFlow()
  const key = positionKey(mode, scope)
  const [size, setSizeState] = useState<Size>(() => (window.localStorage?.getItem('vsm.size') === 'whole' ? 'whole' : 'readable'))
  const setSize = (next: Size) => {
    setSizeState(next)
    window.localStorage?.setItem('vsm.size', next)
  }
  const place = `${key}|${size}`
  const built = useMemo(() => build(bundle, mode, scope, viewState, selected), [bundle, mode, scope, viewState, selected])
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode<NodeData>>(built.nodes)
  // Boxes that are still there keep their measured size, so the arrows do not jump on an edit.
  useEffect(() => setNodes((old) => {
    const sizes = new Map(old.map((n) => [n.id, n.measured]))
    return built.nodes.map((n) => (sizes.get(n.id) ? { ...n, measured: sizes.get(n.id) } : n))
  }), [built.nodes, setNodes])

  const insertable = props.insertOn !== undefined
  // A box being dragged moves at once; its arrows follow as soon as there is time.
  const settled = useDeferredValue(nodes)
  const routes = useMemo(() => (settled.every((n) => n.measured?.width) ? routeAll(boxesOf(settled), linesOf(built.edges, insertable)) : null),
    [settled, built.edges, insertable])
  // With a step chosen, its own arrows stand out and the rest step back.
  const chosenStep = selected && built.nodes.some((n) => n.id === selected) ? selected : null
  const edges = useMemo(() => built.edges.map((e) => {
    const own = e.source === chosenStep || e.target === chosenStep
    return { ...e, data: { ...e.data, route: routes?.get(e.id) }, className: `${e.className} ${chosenStep ? (own ? 'own' : 'aside') : ''}` }
  }), [built.edges, routes, chosenStep])

  // Fit when the view changes or the user asks, once the nodes have been measured.
  const measured = useNodesInitialized()
  const framed = useRef('')
  useEffect(() => {
    if (!measured) return
    // A new box is measured too, but the map must not move under the hand that is placing it.
    const request = `${bundle.version.id}|${place}|${props.fitSignal}`
    if (framed.current === request) return
    const { width, height } = props.box.current!.getBoundingClientRect()
    framed.current = request
    const look = props.looking.current
    if (look && look.keepFor === bundle.version.id && look.place === place && (look.signal ?? props.fitSignal) === props.fitSignal) {
      look.signal = props.fitSignal
      flow.setViewport(look.at)
      return
    }
    if (size === 'whole') {
      const all = flow.getNodesBounds(flow.getNodes())
      const zoom = Math.min((width - 72) / all.width, (height - 96) / all.height, 1)
      flow.setViewport({ x: (width - all.width * zoom) / 2 - all.x * zoom, y: (height - all.height * zoom) / 2 - all.y * zoom, zoom }, { duration: 150 })
      return
    }
    const edge = bundle.graph.edges?.find((e) => e.id === props.focus)
    const wanted = edge ? [edge.source, edge.target] : props.focus ? [props.focus] : []
    if (wanted.length > 0 && wanted.every((id) => flow.getNode(id))) {
      const b = flow.getNodesBounds(wanted)
      flow.setCenter(b.x + b.width / 2, b.y + b.height / 2, { zoom: Math.min(Math.max(flow.getZoom(), READABLE), 1), duration: 200 })
      return
    }
    // The step to show is not on the canvas yet: look again when it is.
    if (wanted.length > 0) framed.current = ''
    // Keep the text readable. A map that does not fit starts at its beginning and is panned.
    const b = flow.getNodesBounds(flow.getNodes())
    const fits = Math.min((width - 48) / b.width, (height - 48) / b.height)
    const zoom = Math.min(Math.max(fits, READABLE), 1)
    const along = (room: number, start: number, length: number) =>
      (length * zoom + 48 <= room ? (room - length * zoom) / 2 : 24) - start * zoom
    // On a low screen, the steps matter more than the title above them.
    // It opens on the row where the work starts, also when another step was dragged far away.
    const first = flow.getNodes().filter((n) => n.type === 'Activity' && !n.parentId).sort((p, q) => p.position.x - q.position.x)[0]
    const top = first ? first.position.y : NaN
    const y = along(height, b.y, b.height)
    const stepsEnd = (top + SIZE.actH) * zoom + y
    const lift = Number.isFinite(top) ? Math.max(0, stepsEnd - (height - 16)) : 0
    flow.setViewport({ x: along(width, b.x, b.width), y: y - lift, zoom }, { duration: 150 })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [measured, mode, scope, size, props.fitSignal, bundle.version.id])


  const savePosition = useCallback((id: string, position: { x: number; y: number }) => {
    const positions = { ...(viewState.positions ?? {}) }
    positions[key] = { ...(positions[key] ?? {}), [id]: { x: Math.round(position.x), y: Math.round(position.y) } }
    props.setViewState({ ...viewState, positions })
  }, [viewState, key, props])

  const onConnect = useCallback((c: Connection) => {
    if (readOnly || !c.source || !c.target || c.source === c.target) return
    props.apply([{ op: 'add_edge', edge: { id: newId('e'), type: props.flowType, source: c.source, target: c.target } }])
  }, [readOnly, props])

  const onDrop = useCallback(async (event: DragEvent) => {
    event.preventDefault()
    // The palette sends the node type, and for a stock or a transport its step kind too.
    const [type, stepKind] = event.dataTransfer.getData(DRAG_TYPE).split(':') as [NodeType, string | undefined]
    if (!type || readOnly) return
    const { id, ops } = nodeFor(type, bundle, mode === 'map' ? scope : null, stepKind)
    const position = flow.screenToFlowPosition({ x: event.clientX, y: event.clientY })
    if (await props.apply(ops)) {
      savePosition(id, { x: position.x - 90, y: position.y - 40 })
      props.select(id)
    }
  }, [readOnly, bundle, mode, scope, flow, props, savePosition])

  const actions = useMemo(() => ({
    toggleCollapsed: (id: string) => {
      const set = new Set(viewState.collapsed ?? [])
      if (set.has(id)) set.delete(id); else set.add(id)
      props.setViewState({ ...viewState, collapsed: [...set] })
    },
    open: (id: string) => props.open(id),
    select: (id: string) => props.select(id),
    insertOn: props.insertOn,
    nameOf: (id: string) => bundle.graph.nodes?.find((n) => n.id === id)?.name || 'unnamed',
  }), [viewState, props, bundle])

  return (
    <CanvasActions.Provider value={actions}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onMoveEnd={(_, at) => { props.looking.current = { ...props.looking.current, at, place } }}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        connectionMode={ConnectionMode.Loose}
        nodesConnectable={!readOnly}
        deleteKeyCode={null}
        minZoom={0.1}
        onNodesChange={onNodesChange}
        onNodeDragStop={(_, node) => savePosition(node.id, node.position)}
        onNodeClick={(_, node) => { if (!node.id.startsWith('__')) props.select(node.id) }}
        onNodeDoubleClick={(_, node) => { if ((node.data.childCount ?? 0) > 0 && mode === 'map') props.open(node.id) }}
        onEdgeClick={(_, edge: FlowEdge) => props.select(edge.id)}
        onPaneClick={() => props.select(null)}
        onConnect={onConnect}
        onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'copy' }}
        onDrop={onDrop}
        proOptions={{ hideAttribution: false }}
      >
        <Background gap={24} size={1.7} color="var(--paper-dot)" />
        <Controls showInteractive={false} />
        {size === 'readable' && !props.insertOn && <MiniMap pannable zoomable ariaLabel="Overview of the whole map" nodeColor="var(--line-strong)" maskColor="var(--mask)" bgColor="var(--surface)" />}
        <Panel position="top-right">
          <div className="segmented size" role="group" aria-label="Map size">
            <button aria-pressed={size === 'readable'} onClick={() => setSize('readable')} title="Keep the text large and move across the map">Easy to read</button>
            <button aria-pressed={size === 'whole'} onClick={() => setSize('whole')} title="Shrink the map until all of it shows">Whole map</button>
          </div>
        </Panel>
      </ReactFlow>
    </CanvasActions.Provider>
  )
}

export function Canvas(props: Props) {
  const box = useRef<HTMLDivElement>(null)
  return (
    <div className="canvas" data-testid="canvas" ref={box}>
      <ReactFlowProvider><Inner {...props} box={box} /></ReactFlowProvider>
    </div>
  )
}
