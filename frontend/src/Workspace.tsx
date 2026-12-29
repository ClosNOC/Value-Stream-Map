// The integrated workspace: palette, canvas, inspector, dashboard and issues.

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { ApiError, api, type Bundle, type FlowType, type IssueView, type MetricResult, type NodeType, type Operation, type StepKind, type ViewState } from './api'
import { Canvas, DRAG_TYPE, nodeFor, type Looking } from './Canvas'
import { Draft, saveTime } from './edits'
import { Feedback } from './Feedback'
import { saveFile } from './files'
import { Inspector } from './Inspector'
import { positionKey, type Mode } from './layout'
import { TargetList } from './Company'
import { Compare } from './Compare'
import { overwrites } from './merge'
import { Overview } from './Overview'
import { Present } from './Present'
import { Dashboard, Explanation, Issues, Tag } from './Panels'
import { QuickAdd } from './QuickAdd'
import { Problems, rememberCompany } from './Shell'
import { StepTable } from './StepTable'
import { PAPERS, applyPaper, savedPaper } from './paper'
import { InsideFlow } from './InsideFlow'
import { Insights } from './Insights'
import { TimeLine, TimeStory } from './TimeStory'

const PALETTE: { type: NodeType; label: string; hint: string; stepKind?: string }[] = [
  { type: 'Activity', label: 'Activity', hint: 'A step of work' },
  { type: 'Activity', stepKind: 'Stock', label: 'Stock', hint: 'Material or work sitting and waiting' },
  { type: 'Activity', stepKind: 'Transport', label: 'Transport', hint: 'A move from one place to another' },
  { type: 'Customer', label: 'Customer', hint: 'Who requests and receives' },
  { type: 'ExternalParty', label: 'External party', hint: 'Supplier or other outside party' },
  { type: 'InformationSystem', label: 'Information system', hint: 'An IT system or application' },
  { type: 'Annotation', label: 'Annotation', hint: 'A note or improvement callout' },
]

const FLOWS: { type: FlowType; label: string }[] = [
  { type: 'WorkFlow', label: 'Work' },
  { type: 'MaterialFlow', label: 'Material' },
  { type: 'InformationFlow', label: 'Information' },
]

type View = Mode | 'overview' | 'time' | 'analysis' | 'table' | 'compare'

interface Snapshot { graph: Bundle['graph']; scope: Bundle['scope'] }

const ELSEWHERE = 'This map was also changed somewhere else, in another window or by an assistant. You now see both changes.'

/** Earlier states of the map, readable at once by the next edit in line. */
function useSteps() {
  const [steps, setSteps] = useState<Snapshot[]>([])
  const now = useRef<Snapshot[]>([])
  const set = useCallback((next: Snapshot[] | ((x: Snapshot[]) => Snapshot[])) => {
    now.current = typeof next === 'function' ? next(now.current) : next
    setSteps(now.current)
  }, [])
  return [steps, set, now] as const
}

const VIEW_NAME: Record<View, string> = { overview: 'Overview', time: 'Time', analysis: 'Analysis', map: 'Map', topology: 'All steps', table: 'Table', compare: 'Before and after' }

export function Workspace({ versionId, initialEntity, goHome, goCompany, goVersion }: {
  versionId: string
  initialEntity?: string
  goHome: () => void
  goCompany: (organization?: string | null) => void
  goVersion: (id: string) => void
}) {
  const [bundle, setBundle] = useState<Bundle | null>(null)
  const [modelName, setModelName] = useState('')
  const [problems, setProblems] = useState<string[]>([])
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [selected, setSelectedState] = useState<string | null>(null)
  const selectedRef = useRef<string | null>(null)
  const setSelected = useCallback((id: string | null) => {
    selectedRef.current = id
    setSelectedState(id)
    if (id) setSettingsOpen(false)
  }, [])
  // The step just added, whose name is ready to be typed over.
  const [justAdded, setJustAdded] = useState<string | null>(null)
  const [view, setView] = useState<View>('map')
  const keep = useRef<{ to: string; from: string; view: View; selected: string | null; scope: string | null } | null>(null)
  const looking = useRef<Looking | null>(null)
  const [switching, setSwitching] = useState(false)
  const [paper, setPaper] = useState(savedPaper)
  const mode: Mode = view === 'topology' ? 'topology' : 'map'
  const comparing = view === 'compare'
  const [presenting, setPresenting] = useState(false)
  const [overTime, setOverTime] = useState(false)
  const [scope, setScope] = useState<string | null>(null)
  const [flowType, setFlowType] = useState<FlowType>('WorkFlow')
  const [viewState, setViewStateLocal] = useState<ViewState>({})
  const [explain, setExplain] = useState<MetricResult | null>(null)
  const [fitSignal, setFitSignal] = useState(0)
  const [focus, setFocus] = useState<string | null>(null)
  const frame = useCallback((around: string | null = null) => { setFocus(around); setFitSignal((n) => n + 1) }, [])
  const [saving, setSaving] = useState(0)
  // The results panel starts closed on a short screen, so the map keeps its room. The
  // choice is remembered.
  const [panelOpen, setPanelOpenState] = useState(() => {
    const saved = window.localStorage?.getItem('vsm.results')
    return saved ? saved === 'open' : window.innerHeight >= 820
  })
  const setPanelOpen = (update: (open: boolean) => boolean) => setPanelOpenState((open) => {
    const next = update(open)
    window.localStorage?.setItem('vsm.results', next ? 'open' : 'closed')
    return next
  })
  // The editing panels start hidden on a narrow screen, so the map has the width. The
  // choice is remembered.
  const [editing, setEditingState] = useState(() => {
    const saved = window.localStorage?.getItem('vsm.editing')
    return saved ? saved === 'on' : window.innerWidth >= 1400
  })
  const setEditing = (on: boolean) => {
    setEditingState(on)
    window.localStorage?.setItem('vsm.editing', on ? 'on' : 'off')
    frame(selectedRef.current)
  }
  // The other half of the pair: today's map for an improved version, or the reverse.
  const [pair, setPair] = useState<{ today?: string | null; improved?: string | null }>({})
  // Kept outside the drawing as well, so that quick undos each take the step after the last one.
  const [undo, setUndo, undoNow] = useSteps()
  const [redo, setRedo, redoNow] = useSteps()
  const [stream, setStream] = useState('')
  const [notice, setNotice] = useState<string | null>(null)
  const saveTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])

  // The newest state of the draft, and a queue: edits made faster than the server answers
  // are applied in order, each on the result of the one before.
  const latest = useRef<Bundle | null>(null)
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const show = (b: Bundle | null) => { latest.current = b; setBundle(b) }

  useEffect(() => {
    let live = true
    // Going between today's map and the improved one keeps the tab, the level, the step and the
    // spot on the map; the old one stays on the screen until the new one is there.
    const kept = keep.current?.to === versionId ? keep.current : null
    if (!kept) {
      show(null); setSelected(null); setScope(null); setView('map'); setPair({}); setFocus(null)
    }
    setUndo([]); setRedo([]); setProblems([]); setNotice(null)
    api.getVersion(versionId).then(async (b) => {
      if (!live) return
      const [model, vs] = await Promise.all([api.getModel(b.version.model_id), api.getViewState(b.version.model_id)])
      if (!live) return
      // Home is the company of the map someone last worked on.
      rememberCompany(b.graph.title_block?.organization ?? '')
      setModelName(model.name); setStream(model.value_stream?.name || model.name); setViewStateLocal(vs); show(b)
      if (kept) {
        const has = (id: string | null) => id !== null && (b.graph.nodes?.some((n) => n.id === id) || b.graph.edges?.some((e) => e.id === id))
        const inner = b.views.topology.nodes.some((n) => n.parent)
        setSelected(has(kept.selected) ? kept.selected : null)
        setScope(has(kept.scope) ? kept.scope : null)
        setView(kept.view === 'compare' && !b.graph.improves ? 'time' : kept.view === 'topology' && !inner ? 'map' : kept.view)
        setPair({ today: kept.from, improved: kept.from })
        setSwitching(false)
      }
      // A map with no steps yet is there to be built.
      const hasSteps = b.graph.nodes?.some((n) => n.type === 'Activity')
      if (b.version.status === 'draft' && !hasSteps) setEditingState(true)
      if (hasSteps && !initialEntity && !kept) setView('overview')
      api.listModels().then((all) => {
        if (!live) return
        const me = all.find((m) => m.id === b.version.model_id)
        setPair({
          today: me?.improves?.version_id ?? null,
          improved: all.find((m) => m.improves?.model_id === b.version.model_id)?.latest_version_id ?? null,
        })
      }).catch(() => {})
      // Arriving from the company view with something to look at.
      if (initialEntity) {
        const edge = b.graph.edges?.find((e) => e.id === initialEntity)
        const anchor = edge ? edge.source : initialEntity
        setScope(b.views.topology.nodes.find((n) => n.id === anchor)?.parent ?? null)
        setSelected(initialEntity)
        setFocus(initialEntity)
      }
    }).catch((e) => { setSwitching(false); fail(e) })
    return () => { live = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [versionId, initialEntity])

  const archived = bundle?.version.archived ?? false
  const readOnly = bundle?.version.status !== 'draft' || archived
  const [putAway, setPutAway] = useState(false)

  const setViewState = useCallback((next: ViewState) => {
    setViewStateLocal(next)
    if (!bundle) return
    clearTimeout(saveTimer.current)
    const modelId = bundle.version.model_id
    saveTimer.current = setTimeout(() => { api.putViewState(modelId, next).catch(() => {}) }, 400)
  }, [bundle])

  const send = useCallback((make: (b: Bundle) => Operation[], record: 'edit' | 'undo' | 'redo', done?: () => void): Promise<boolean> => {
    const meant = latest.current?.version.id
    const job = queue.current.then(async () => {
      const now = latest.current
      if (!now || now.version.id !== meant) return false // never edit a map opened since
      let ops = make(now)
      if (ops.length === 0) return true
      let before: Snapshot = { graph: now.graph, scope: now.scope }
      setSaving((n) => n + 1)
      try {
        let joined = false
        const next = await api.apply(now.version.id, ops, now.version.fingerprint).catch(async (e) => {
          if (!(e instanceof ApiError && e.status === 409) || record !== 'edit') throw e
          // Someone else (another window, an assistant) changed the map first. When they left
          // this part alone, both changes are kept.
          const fresh = await api.getVersion(now.version.id)
          if (latest.current?.version.id !== now.version.id) throw e
          show(fresh); setUndo([]); setRedo([])
          if (fresh.version.status !== 'draft' || overwrites(ops, now, fresh)) throw e
          ops = make(fresh)
          before = { graph: fresh.graph, scope: fresh.scope }
          joined = true
          return api.apply(now.version.id, ops, fresh.version.fingerprint)
        })
        if (latest.current?.version.id !== now.version.id) return true // another map was opened meanwhile
        show(next); setProblems([])
        if (record === 'edit') { setUndo((u) => [...u.slice(-49), before]); setRedo([]) }
        if (joined) setNotice(ELSEWHERE)
        if (record === 'undo') setRedo((r) => [...r, before])
        if (record === 'redo') setUndo((u) => [...u, before])
        done?.()
        return true
      } catch (e) {
        fail(e)
        if (e instanceof ApiError && e.status === 409 && record !== 'edit') {
          setUndo([]); setRedo([])
          const fresh = await api.getVersion(now.version.id).catch(() => null)
          if (fresh && latest.current?.version.id === now.version.id) show(fresh)
        }
        return false
      } finally { setSaving((n) => n - 1) }
    })
    queue.current = job.catch(() => {})
    return job
  }, [setUndo, setRedo])

  const change = useCallback((make: (b: Bundle) => Operation[], done?: () => void) => send(make, 'edit', done), [send])
  const apply = useCallback((ops: Operation[]) => send(() => ops, 'edit'), [send])

  // The step to go back to is chosen when its turn comes, not when the button is pressed.
  const step = (record: 'undo' | 'redo', steps: typeof undoNow, set: typeof setUndo) => send((b) => {
    const last = steps.current.at(-1)
    return last ? [{ op: 'replace_graph', graph: last.graph, scope: last.scope ?? null, expected: b.version.fingerprint }] : []
  }, record, () => set((x) => x.slice(0, -1)))
  const stepBack = () => step('undo', undoNow, setUndo)
  const stepForward = () => step('redo', redoNow, setRedo)

  // Coming back to this window: show what someone else, or an assistant, did meanwhile.
  useEffect(() => {
    const look = async () => {
      await queue.current
      const now = latest.current
      if (!now || now.version.status !== 'draft' || document.visibilityState !== 'visible') return
      const fresh = await api.getVersion(now.version.id).catch(() => null)
      if (!fresh || latest.current !== now || fresh.version.fingerprint === now.version.fingerprint) return
      show(fresh); setUndo([]); setRedo([]); setNotice(ELSEWHERE)
    }
    window.addEventListener('focus', look)
    return () => window.removeEventListener('focus', look)
  }, [setUndo, setRedo])

  const parentOf = useMemo(() => new Map(bundle?.views.topology.nodes.map((n) => [n.id, n.parent]) ?? []), [bundle])
  const names = useMemo(() => {
    const m = new Map<string, string>([['model', 'Whole map']])
    for (const n of bundle?.graph.nodes ?? []) m.set(n.id, n.name || n.id)
    for (const e of bundle?.graph.edges ?? []) m.set(e.id, `${m.get(e.source) ?? e.source} → ${m.get(e.target) ?? e.target}`)
    return m
  }, [bundle])

  // Bring an entity into view: lower-level activities live in their parent's scope.
  const reveal = useCallback((id: string) => {
    const edge = bundle?.graph.edges?.find((e) => e.id === id)
    const anchor = edge ? edge.source : id
    if (mode === 'map') setScope(parentOf.get(anchor) ?? null)
    if (view !== 'topology') setView('map')
    setSelected(id)
    frame(id)
  }, [bundle, mode, view, parentOf, setSelected, frame])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (presenting) return // the slides have their own keys
      const target = e.target as HTMLElement
      const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
      if (e.key === 'Escape') {
        if (explain) setExplain(null)
        else if (typing) target.blur()
        else { setSelected(null); setSettingsOpen(false) }
        return
      }
      // In a table cell nothing has been typed in, undo means the last change to the map.
      const undoing = (e.ctrlKey || e.metaKey) && ['z', 'y'].includes(e.key.toLowerCase()) && target.dataset.clean === 'true'
      if ((typing && !undoing) || readOnly || !bundle) return
      if ((e.key === 'Delete' || e.key === 'Backspace') && selected && (view === 'map' || view === 'topology')) {
        const isNode = bundle.graph.nodes?.some((n) => n.id === selected)
        apply([isNode ? { op: 'remove_node', id: selected } : { op: 'remove_edge', id: selected }])
        setSelected(null)
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); if (e.shiftKey) stepForward(); else stepBack() }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); stepForward() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  if (!bundle) {
    return <main className="loading">{problems.length ? problems.join(' ') : 'Opening the map…'} <button className="link" onClick={goHome}>Back to the home page</button></main>
  }

  /** Add a step after the selected one, or at the end, already connected. */
  const addStep = (name: string | null, kind: StepKind = 'Work') => {
    let id = ''
    return change((b) => {
      const draft = new Draft(b.graph)
      id = draft.addStep(name, view === 'map' ? scope : null, view === 'map' ? selectedRef.current : null, kind)
      return draft.ops
    }, () => {
      if (view === 'table') return
      setSelected(id)
      frame(id)
      if (!name) setJustAdded(id)
    })
  }
  const insertOn = (edgeId: string) => {
    let id = ''
    change((b) => {
      const draft = new Draft(b.graph)
      id = draft.insertOn(edgeId, null)
      return draft.ops
    }, () => { setSelected(id); frame(id); setJustAdded(id) })
  }

  const addFromPalette = async (type: NodeType, stepKind?: string) => {
    // A step goes into the flow. Dragging it onto the map instead leaves it unconnected.
    if (type === 'Activity') { addStep(null, (stepKind ?? 'Work') as StepKind); return }
    const { id, ops } = nodeFor(type, bundle, mode === 'map' ? scope : null, stepKind)
    if (await apply(ops)) setSelected(id)
  }

  const resetLayout = () => {
    const positions = { ...(viewState.positions ?? {}) }
    delete positions[positionKey(mode, scope)]
    setViewState({ ...viewState, positions })
    frame()
  }

  const exportJson = async () => {
    const doc = await api.exportDocument(bundle.version.id)
    saveFile(`${modelName || 'value-stream-map'}.vsm.json`, JSON.stringify(doc, null, 2))
  }

  const publish = async () => {
    await queue.current
    try { show(await api.publish(bundle.version.id)); setProblems([]); setUndo([]); setRedo([]) } catch (e) { fail(e) }
  }
  const archive = async () => {
    await queue.current
    try { await api.archive(bundle.version.model_id); goHome() } catch (e) { setPutAway(false); fail(e) }
  }
  const bringBack = async () => {
    try { await api.restore(bundle.version.model_id); show(await api.getVersion(bundle.version.id)) } catch (e) { fail(e) }
  }
  const improve = async () => {
    try { goVersion((await api.createImproved(bundle.version.id)).version_id) } catch (e) { fail(e) }
  }
  const editAgain = async () => {
    try { goVersion((await api.newDraft(bundle.version.id)).version_id) } catch (e) { fail(e) }
  }
  const acknowledge = async (issue: IssueView, reason: string) => {
    try {
      await api.acknowledge(bundle.version.model_id, issue.rule_id, issue.entity_ids ?? [], reason)
      show(await api.getVersion(bundle.version.id))
    } catch (e) { fail(e) }
  }

  const improves = (bundle.graph as { improves?: { name: string } | null }).improves ?? null
  const inside = bundle.views.insights.inside.find((i) => i.activity_id === scope)
  const setInnerTime = (id: string, text: string) => saveTime(change, id, 'process_time', text)
  const trail: { id: string | null; name: string }[] = []
  for (let cur: string | null | undefined = scope; cur; cur = parentOf.get(cur)) trail.unshift({ id: cur, name: names.get(cur) ?? cur })

  // What the next typed step will follow, so that nobody has to guess.
  const steps = new Draft(bundle.graph)
  const chosen = selected && steps.activity(selected) && (parentOf.get(selected) ?? null) === scope ? selected : null
  const follows = chosen ?? steps.last(scope)
  /** To the other one of the pair: today's map or the improved version. */
  const swap = (to: string, next: View = view) => {
    keep.current = { to, from: versionId, view: next, selected, scope }
    if (looking.current) looking.current = { at: looking.current.at, place: looking.current.place, keepFor: to }
    setSwitching(true)
    goVersion(to)
  }
  const go = (next: View) => { setView(next); if (next === 'topology') setScope(null); if (next === 'table') setSelected(null); frame(next === 'map' ? selectedRef.current : null) }
  const canUndo = !readOnly && (editing || view === 'table' || undo.length > 0)
  const nested = bundle.views.topology.nodes.some((n) => n.parent)
  const inspecting = !comparing && (selected || settingsOpen)

  return (
    <div className="workspace" inert={switching}>
      <header className={`topbar ${canUndo || editing || view === 'map' || view === 'topology' || view === 'table' ? 'is-full' : ''}`}>
        <button className="link" onClick={goHome} title="Back to the home page">← {bundle.graph.title_block?.organization || 'Home'}</button>
        <h1 title={modelName}>{modelName}</h1>
        <span className={`status status-${bundle.version.status}`}>Version {bundle.version.number} · {readOnly && !archived ? 'locked' : archived ? 'archived' : 'draft'}</span>
        {!readOnly && <span className="saved muted" role="status">{saving > 0 ? 'Saving…' : undo.length > 0 ? 'All changes saved' : ''}</span>}

        {/* Today's map and its improved version: always one click apart, in both directions. */}
        {improves ? (
          <div className="segmented pair" role="group" aria-label="Today or improved">
            <button disabled={!pair.today} onClick={() => pair.today && swap(pair.today)}
              title={pair.today ? `Go back to “${improves.name}”` : `“${improves.name}” is not among your maps`}>Today</button>
            <button aria-pressed="true" title="You are on the improved version">Improved</button>
          </div>
        ) : pair.improved ? (
          <div className="segmented pair" role="group" aria-label="Today or improved">
            <button aria-pressed="true" title="You are on today’s map">Today</button>
            <button onClick={() => swap(pair.improved!)} title="Go to the improved version of this map">Improved</button>
          </div>
        ) : null}

        <div className="segmented" role="tablist" aria-label="View">
          <button role="tab" aria-selected={view === 'overview'} onClick={() => go('overview')} title="The whole map as one simple picture">Overview</button>
          <button role="tab" aria-selected={view === 'time'} onClick={() => go('time')} title="How long it takes, and which steps take the longest">Time</button>
          <button role="tab" aria-selected={view === 'map'} onClick={() => go('map')} title="The map as it is usually drawn, one level at a time">Map</button>
          <button role="tab" aria-selected={view === 'table'} title="The same map as a table. Fill it in like a spreadsheet, or paste from Excel" onClick={() => go('table')}>Table</button>
          {/* The other views live in the More menu. The one that is open shows here too. */}
          {view === 'analysis' && <button role="tab" aria-selected="true">Analysis</button>}
          {view === 'topology' && <button role="tab" aria-selected="true">All steps</button>}
          {!improves && pair.improved && <button role="tab" aria-selected={false} title="This map beside its improved version" onClick={() => swap(pair.improved!, 'compare')}>Before and after</button>}
          {improves && <button role="tab" aria-selected={comparing} title={`This map beside “${improves.name}”`} onClick={() => go('compare')}>Before and after</button>}
        </div>
        <div className="spacer" />
        {canUndo && <button onClick={stepBack} disabled={undo.length === 0} title="Undo (Ctrl+Z)">Undo</button>}
        {canUndo && <button onClick={stepForward} disabled={redo.length === 0} title="Redo (Ctrl+Y)">Redo</button>}
        {(view === 'map' || view === 'topology') && <button aria-pressed={editing} onClick={() => setEditing(!editing)}
          title={editing ? 'Hide the editing panels and give the map the whole width' : 'Show the panels for adding and changing steps'}>
          {editing ? 'Done editing' : 'Edit'}
        </button>}
        {bundle.views.presentation.state === 'value' && <button onClick={() => setPresenting(true)} title="Show this map as a few simple pictures, for a meeting">Present</button>}
        <Feedback page={`Map “${modelName}”, ${VIEW_NAME[view]}`} />
        <details className="more">
          <summary>More</summary>
          <div className="more-menu" onClick={(e) => (e.currentTarget.parentElement as HTMLDetailsElement).removeAttribute('open')}>
            <button onClick={() => go('analysis')} title="What can change, what would help most, and how sure the numbers are">Analysis</button>
            {nested && <button onClick={() => go('topology')} title="Every step at every level, with the smaller steps shown inside the bigger ones">All steps</button>}
            <hr />
            <button onClick={() => goCompany(bundle.graph.title_block?.organization || undefined)}>Dependencies in the company</button>
            <button onClick={() => { setSelected(null); setSettingsOpen(true) }} title="Company, working hours, demand and scope">Map settings</button>
            <button onClick={resetLayout} title="Put every box back where the tool would place it">Tidy up the layout</button>
            <button onClick={exportJson} title="Save this map as a file you can keep or send">Save as file</button>
            {!archived && <button onClick={() => setPutAway(true)} title="Take this map out of every list. You can bring it back">Archive this map</button>}
            {!readOnly && <button onClick={publish} title="Keeps this version exactly as it is now. You can still start a new version later">Lock this version</button>}
            {/* The menu stays open, so the backgrounds can be tried one after the other. */}
            <div className="papers" role="group" aria-label="Background" onClick={(e) => e.stopPropagation()}>
              <span>Background</span>
              {PAPERS.map((p) => (
                <button key={p.id} aria-pressed={paper === p.id} data-paper={p.id} onClick={() => { applyPaper(p.id); setPaper(p.id) }}>{p.name}</button>
              ))}
            </div>
          </div>
        </details>
        {archived ? <button className="primary" onClick={bringBack}>Bring back</button>
          : readOnly && <button className="primary" onClick={editAgain} title="Locked maps are kept as they are. This starts a new version you can change">Edit as new draft</button>}
      </header>

      <Problems problems={problems} lead="That change was not applied." onDismiss={() => setProblems([])} />
      {putAway && (
        <div className="notice-ask workspace-notice" role="group" aria-label="Archive this map?">
          Archive this map{pair.improved && !improves ? ' and its improved version' : ''}? It leaves every page and the advice. You can bring it back from Home, Archived maps.{' '}
          <button className="primary" onClick={archive}>Archive</button> <button onClick={() => setPutAway(false)}>Keep it</button>
        </div>
      )}
      {archived && <div className="notice-ask workspace-notice" role="status">This map is in the archive, so it cannot be changed until you bring it back.</div>}
      {notice && <div className="notice-ask workspace-notice" role="status">{notice} <button className="link" onClick={() => setNotice(null)}>Close</button></div>}

      <div className={`body ${editing ? '' : 'reading'}`}>
        {editing && (view === 'map' || view === 'topology') && <nav className="palette" aria-label="Palette">
          <h3>Add to the map</h3>
          {PALETTE.map((p) => (
            <button key={p.label} className="palette-item" draggable={!readOnly} disabled={readOnly} title={`${p.hint}. ${p.type === 'Activity' ? 'Click to add it to the flow, or drag it anywhere.' : 'Drag onto the map, or click.'}`}
              onDragStart={(e) => { e.dataTransfer.setData(DRAG_TYPE, p.stepKind ? `${p.type}:${p.stepKind}` : p.type); e.dataTransfer.effectAllowed = 'copy' }}
              onClick={() => addFromPalette(p.type, p.stepKind)}>
              {p.label}
            </button>
          ))}
          <h3>Lines you draw carry</h3>
          <div className="segmented vertical" role="radiogroup" aria-label="Flow type for new connections">
            {FLOWS.map((f) => (
              <button key={f.type} role="radio" aria-checked={flowType === f.type} onClick={() => setFlowType(f.type)}>{f.label}</button>
            ))}
          </div>
          <p className="muted">To join two boxes, drag from the edge of one to the other.</p>
        </nav>}

        <main className="stage">
          {comparing ? (
            <Compare versionId={bundle.version.id} revision={bundle} openBefore={goVersion} />
          ) : view === 'overview' ? (
            <Overview view={bundle.views.overview} start={bundle.views.start} selected={selected} readOnly={readOnly} change={change} onSelect={setSelected}
              onMap={() => go('map')} onAnalysis={() => go('analysis')} />
          ) : view === 'time' ? (
            <TimeStory bundle={bundle} selected={selected} readOnly={readOnly} change={change}
              onSelect={setSelected} onShowOnMap={reveal} onTable={() => go('table')} onAnalysis={() => go('analysis')}
              onImprove={!improves && !pair.improved ? improve : undefined} onCompare={improves ? () => go('compare') : undefined} />
          ) : view === 'analysis' ? (
            <Insights bundle={bundle} readOnly={readOnly} change={change} onShow={reveal} />
          ) : view === 'table' ? (
            <>
              <StepTable bundle={bundle} readOnly={readOnly} change={change} addStep={addStep} onDetails={setSelected} />
              <TimeLine story={bundle.views.conventional_map.time_story} onOpen={() => go('time')} onSelect={setSelected} />
            </>
          ) : (
            <>
          {mode === 'map' && scope && (
            <div className="crumbs" aria-label="Level">
              <button className="link" disabled={!scope} onClick={() => setScope(null)}>Value stream</button>
              {trail.map((t) => (
                <span key={t.id}> › <button className="link" disabled={t.id === scope} onClick={() => setScope(t.id)}>{t.name}</button></span>
              ))}
              {scope && <span className="muted">, the steps inside this activity</span>}
              {inside && <span className="segmented crumbs-view" role="group" aria-label="Show the steps as">
                <button aria-pressed={!overTime} onClick={() => setOverTime(false)}>Drawing</button>
                <button aria-pressed={overTime} onClick={() => setOverTime(true)}>Over time</button>
              </span>}
            </div>
          )}
          {editing && !readOnly && mode === 'map' && (
            <QuickAdd key={scope ?? 'root'} first={!follows} after={follows ? names.get(follows) ?? null : null} onAdd={addStep} onTable={() => go('table')} />
          )}
          {mode === 'map' && inside && overTime ? (
            <div className="inside-stage">
              <InsideFlow key={inside.activity_id} inside={inside} selected={selected} readOnly={readOnly} onSelect={setSelected} onTime={setInnerTime} />
            </div>
          ) : <Canvas looking={looking} bundle={bundle} mode={mode} scope={scope} viewState={viewState} selected={selected} flowType={flowType}
            readOnly={readOnly} apply={apply} select={setSelected} open={(id) => { setView('map'); setScope(id); setSelected(null); setFocus(null) }}
            setViewState={setViewState} fitSignal={fitSignal} focus={focus} insertOn={editing && !readOnly ? insertOn : undefined} />}
          {mode === 'map' && !scope && (
            <TimeLine story={bundle.views.conventional_map.time_story} flows={bundle.views.conventional_map.flows} onOpen={() => go('time')} onSelect={reveal} />
          )}
          <button className="lower-toggle" aria-expanded={panelOpen}
            onClick={() => { setPanelOpen((o) => !o); frame(selected) }}>
            {panelOpen ? 'Hide' : 'Show'} the results
            {!panelOpen && <span className="count">{bundle.analysis.issues.filter((i) => !i.acknowledgement).length} to check</span>}
          </button>
          {panelOpen && (
            <div className="lower">
              <Dashboard analysis={bundle.analysis} onExplain={setExplain} />
              <section className="lookfirst" aria-label="Where to look first">
                <h3>Where to look first <Tag tag="X" /></h3>
                <TargetList targets={bundle.targets} showStream={false} onOpen={(t) => { if (t.entity_ids[0]) reveal(t.entity_ids[0]) }} />
              </section>
              <Issues issues={bundle.analysis.issues} readOnly={readOnly} onAcknowledge={acknowledge}
                onSelect={(ids) => { if (ids[0]) reveal(ids[0]) }} />
            </div>
          )}
            </>
          )}
        </main>

        {/* The details panel appears for what you click, and for the map's settings on request. */}
        {inspecting && (
          <Inspector bundle={bundle} selected={selected} readOnly={readOnly} apply={apply} select={setSelected}
            justAdded={justAdded} onNamed={() => setJustAdded(null)} close={() => { setSelected(null); setSettingsOpen(false) }}
            open={(id) => { setView('map'); setScope(id); setSelected(null); frame() }} />
        )}
      </div>

      {presenting && <Present bundle={bundle} title={stream} compareId={improves ? (pair.today ? versionId : null) : pair.improved ?? null} onClose={() => setPresenting(false)} />}
      {explain && <Explanation m={explain} names={names} onClose={() => setExplain(null)} onSelect={reveal} />}
    </div>
  )
}
