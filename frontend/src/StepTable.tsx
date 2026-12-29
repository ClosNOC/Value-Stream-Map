// The same map as a table: one row per step, edited like a spreadsheet. Every change goes to
// the server as operations, exactly as edits on the drawing do.

import { useEffect, useRef, useState, type KeyboardEvent } from 'react'

import type { Activity, Bundle, Operation } from './api'
import { COLUMNS, Draft, pasteInto, type Column } from './edits'
import { readClipboard, showNumber, showTime } from './entry'

const HEAD: Record<Column, { label: string; hint: string }> = {
  name: { label: 'Step', hint: 'Verb plus noun, for example “Enter order”' },
  team: { label: 'Team', hint: 'Who does it. Type a new name to add a team' },
  lead_time: { label: 'Lead time', hint: 'From arriving to finished, waiting included. A bare number means days' },
  process_time: { label: 'Process time', hint: 'Hands-on work only. A bare number means minutes' },
  quality: { label: 'Usable as received', hint: 'Percent complete and accurate (%C&A)' },
  people: { label: 'People', hint: 'How many people do this step' },
  location: { label: 'Location', hint: 'Where it happens' },
}

interface Props {
  bundle: Bundle
  readOnly: boolean
  change: (make: (b: Bundle) => Operation[]) => Promise<boolean>
  addStep: (name: string) => Promise<boolean>
  onDetails: (id: string) => void
}

function Cell({ value, label, row, column, disabled, list, title, onCommit, onBlock }: {
  value: string
  label: string
  row: number
  column: Column
  disabled: boolean
  list?: string
  title?: string
  onCommit: (text: string) => Promise<string | null>
  onBlock: (cells: string[][]) => void
}) {
  const [text, setText] = useState(value)
  const [wrong, setWrong] = useState<string | null>(null)
  const cancelled = useRef(false)
  useEffect(() => { setText(value); setWrong(null) }, [value])

  const commit = async () => {
    if (cancelled.current) { cancelled.current = false; return }
    if (text.trim() === value) { setText(value); setWrong(null); return }
    setWrong(await onCommit(text))
  }
  const move = (e: KeyboardEvent<HTMLInputElement>, by: number) => {
    e.preventDefault()
    const next = e.currentTarget.closest('table')?.querySelector<HTMLInputElement>(`[data-cell="${row + by}:${column}"]`)
    if (next) { next.focus(); next.select() } else e.currentTarget.blur()
  }
  return (
    <td className={`cell cell-${column}`}>
      <input value={text} aria-label={label} disabled={disabled} title={title} list={list} data-cell={`${row}:${column}`}
        data-clean={text === value} aria-invalid={wrong ? true : undefined}
        placeholder={disabled ? '' : '—'} autoComplete="off"
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') move(e, e.shiftKey ? -1 : 1)
          else if (!list && e.key === 'ArrowDown') move(e, 1)
          else if (!list && e.key === 'ArrowUp') move(e, -1)
          else if (e.key === 'Escape') {
            e.stopPropagation()
            cancelled.current = true; setText(value); setWrong(null); e.currentTarget.blur()
          }
        }}
        onPaste={(e) => {
          const pasted = e.clipboardData.getData('text/plain')
          if (!/[\t\n]/.test(pasted.replace(/\r?\n$/, ''))) return
          e.preventDefault()
          setText(value)
          onBlock(readClipboard(pasted))
        }} />
      {wrong && <span className="cell-wrong" role="alert">{wrong}</span>}
    </td>
  )
}

export function StepTable({ bundle, readOnly, change, addStep, onDetails }: Props) {
  const [note, setNote] = useState<{ done: string; problems: string[] } | null>(null)
  const [name, setName] = useState('')
  const lastRow = useRef<HTMLInputElement>(null)

  // Level-1 steps in the order of the map, each followed by the steps inside it.
  const nodes = new Map((bundle.graph.nodes ?? []).map((n) => [n.id, n]))
  const topology = bundle.views.topology.nodes
  const rows: { step: Activity; depth: number }[] = []
  const walk = (id: string, depth: number) => {
    const step = nodes.get(id)
    if (step) rows.push({ step: step as Activity, depth })
    for (const child of topology) if (child.parent === id) walk(child.id, depth + 1)
  }
  for (const b of bundle.views.conventional_map.blocks) walk(b.id, 0)

  // Pasting runs down the steps of the map itself; the steps inside them are filled in by hand.
  const top = rows.filter((r) => r.depth === 0).map((r) => r.step.id)
  const shown = new Map(topology.map((n) => [n.id, n]))
  const teams = bundle.graph.functions ?? []

  const text = (step: Activity, column: Column): string => {
    switch (column) {
      case 'name': return step.name ?? ''
      case 'team': return teams.find((f) => f.id === step.function_id)?.name ?? ''
      case 'lead_time':
      case 'process_time':
        return step.metric_origin === 'RolledUpFromChildren' ? shown.get(step.id)?.[column] ?? '' : showTime(step[column])
      case 'quality': {
        const percent = step.percent_complete_accurate?.percent
        return percent == null ? '' : `${showNumber(percent)}%`
      }
      case 'people': return showNumber(step.resource_count)
      case 'location': return step.location ?? ''
    }
  }

  const commit = async (id: string, column: Column, typed: string): Promise<string | null> => {
    let wrong: string | null = null
    let notes: string[] = []
    const ok = await change((b) => {
      const draft = new Draft(b.graph)
      wrong = draft.set(id, column, typed)
      notes = draft.notes
      return wrong ? [] : draft.ops
    })
    if (notes.length) setNote({ done: 'Saved.', problems: notes })
    return wrong ?? (ok ? null : 'This was not saved.')
  }

  const paste = async (startRow: number, column: Column, cells: string[][]) => {
    if (cells.length === 0) return
    let result = { added: 0, filled: 0, problems: [] as string[] }
    const ok = await change((b) => {
      const p = pasteInto(b.graph, top, startRow, column, cells)
      result = p
      return p.ops
    })
    if (!ok) { setNote({ done: 'Nothing was pasted.', problems: [] }); return }
    const parts = [
      result.added ? `added ${result.added} ${result.added === 1 ? 'step' : 'steps'}` : '',
      result.filled ? `filled ${result.filled} ${result.filled === 1 ? 'cell' : 'cells'}` : '',
    ].filter(Boolean)
    setNote({
      done: parts.length ? `Pasted: ${parts.join(' and ')}. Undo takes it all back.` : 'Nothing was pasted.',
      problems: result.problems,
    })
  }

  return (
    <div className="steps-table" data-testid="steps-table">
      {note && (
        <div className="table-note" role="status">
          <p><strong>{note.done}</strong></p>
          {note.problems.length > 0 && <ul>{note.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>}
          <button className="link" onClick={() => setNote(null)}>Dismiss</button>
        </div>
      )}
      <datalist id="team-names">{teams.map((f) => <option key={f.id} value={f.name} />)}</datalist>
      <table>
        <thead>
          <tr>
            {COLUMNS.map((c) => <th key={c} scope="col" className={`cell-${c}`} title={HEAD[c].hint}>{HEAD[c].label}</th>)}
            <th><span className="sr-only">Details</span></th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ step, depth }, r) => (
            <tr key={step.id} className={depth ? 'inside' : ''} data-testid="step-row">
              {COLUMNS.map((c) => {
                const rolled = step.metric_origin === 'RolledUpFromChildren' && (c === 'lead_time' || c === 'process_time')
                return (
                  <Cell key={c} row={r} column={c} value={text(step, c)} label={`${HEAD[c].label}, ${step.name || 'unnamed step'}`}
                    disabled={readOnly || rolled} title={rolled ? 'Added up from the steps inside' : undefined}
                    list={c === 'team' ? 'team-names' : undefined}
                    onCommit={(typed) => commit(step.id, c, typed)}
                    onBlock={(cells) => {
                      if (depth) setNote({ done: 'Nothing was pasted.', problems: ['A block can be pasted onto the main steps, not onto the steps inside one.'] })
                      else paste(top.indexOf(step.id), c, cells)
                    }} />
                )
              })}
              <td className="cell-more"><button className="link" onClick={() => onDetails(step.id)} aria-label={`Details of ${step.name || 'unnamed step'}`}>Details</button></td>
            </tr>
          ))}
          {!readOnly && (
            <tr className="new-row">
              <td colSpan={COLUMNS.length + 1}>
                <input ref={lastRow} value={name} aria-label="New step" autoComplete="off" autoFocus={rows.length === 0}
                  placeholder={rows.length === 0 ? 'Type the first step and press Enter, or paste rows from Excel here' : 'Add a step, or paste rows from Excel here'}
                  onChange={(e) => setName(e.target.value)}
                  onKeyDown={(e) => {
                    const typed = name.trim()
                    if (e.key !== 'Enter' || !typed) return
                    setName('')
                    addStep(typed).then((ok) => { if (!ok) setName((now) => now || typed) })
                  }}
                  onPaste={(e) => {
                    const pasted = e.clipboardData.getData('text/plain')
                    if (!/[\t\n]/.test(pasted.replace(/\r?\n$/, ''))) return
                    e.preventDefault()
                    paste(top.length, 'name', readClipboard(pasted))
                  }} />
              </td>
            </tr>
          )}
        </tbody>
      </table>
      {!readOnly && (
        <p className="muted table-help">
          Write times as 30 min, 2 h or 1.5 days. Enter moves down and Tab moves across. When you paste
          from Excel, include the heading row and the columns can be in any order.
        </p>
      )}
    </div>
  )
}
