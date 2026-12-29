// Which carrier to call first for a load, and the carriers, routes and rates behind it.
// The order and every amount shown there come from the server; this page only asks and shows.

import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError, api, type CarrierBook, type CarrierPick } from './api'
import { Problems, Shell, rememberCompany } from './Shell'

type Book = Required<CarrierBook>
type Rate = NonNullable<CarrierBook['rates']>[number]
const full = (b: CarrierBook): Book => ({ organization: '', carriers: [], routes: [], rates: [], ...b })

/** "1,250.5" and "$1250.50" as the server wants them; null when it is not an amount. */
export function readAmount(text: string): string | null {
  const t = text.trim().replace(/^\$\s*/, '')
  if (!/^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(t)) return null
  const plain = t.replaceAll(',', '')
  return /[1-9]/.test(plain) ? plain : null
}

function RateCell({ rate, label, change }: { rate?: Rate; label: string; change: (amount: string | null, until: string | null) => void }) {
  const [bad, setBad] = useState(false)
  const amount = rate ? String(rate.amount) : ''
  const commit = (text: string) => {
    if (text.trim() === amount) return setBad(false)
    if (text.trim() === '') { setBad(false); return change(null, null) }
    const read = readAmount(text)
    setBad(read === null)
    if (read !== null) change(read, rate?.valid_until ?? null)
  }
  return (
    <td>
      <input key={amount} className="rate-amount" inputMode="decimal" aria-label={`Rate, ${label}`} aria-invalid={bad} defaultValue={amount} placeholder="No rate"
        onBlur={(e) => commit(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }} />
      {bad && <span className="cell-problem" role="alert">Write an amount, such as 1250.50</span>}
      {rate && <label className="rate-until">good until
        <input key={rate.valid_until ?? ''} type="date" aria-label={`Good until, ${label}`} defaultValue={rate.valid_until ?? ''}
          onBlur={(e) => { if (!e.target.validity.badInput && e.target.value !== (rate.valid_until ?? '')) change(String(rate.amount), e.target.value || null) }} />
      </label>}
    </td>
  )
}

function Picker({ organization, book, revision }: { organization: string; book: Book; revision: number }) {
  const [chosen, setChosen] = useState<string | null>(null)
  const [busy, setBusy] = useState<string[]>([])
  const [pick, setPick] = useState<CarrierPick | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const route = book.routes.find((r) => r.id === chosen) ?? book.routes[0]
  const id = route?.id
  useEffect(() => {
    if (!id) return
    let live = true
    api.pickCarrier(organization, id, busy)
      .then((p) => { if (live) { setPick(p); setProblems([]) } })
      .catch((e: unknown) => { if (live) { setPick(null); setProblems(e instanceof ApiError ? e.problems : [String(e)]) } })
    return () => { live = false }
  }, [organization, id, busy, revision])
  const toggle = (c: string) => setBusy((b) => (b.includes(c) ? b.filter((x) => x !== c) : [...b, c]))
  if (!route) return null
  return (
    <section className="picker" aria-label="Who to call first">
      <div className="picker-routes" role="group" aria-label="Where is the load going?">
        <span>Where is the load going?</span>
        {book.routes.map((r) => <button key={r.id} aria-pressed={r.id === route.id} onClick={() => { setChosen(r.id); setBusy([]) }}>{r.name}</button>)}
      </div>
      <Problems problems={problems} onDismiss={() => setProblems([])} />
      {pick && pick.route_id === route.id && (
        <>
          <h2 className="picker-says" aria-live="polite">{pick.says}{pick.extra && <span>{pick.extra} more than the lowest rate</span>}</h2>
          {pick.cautions.map((c) => <p key={c} className="picker-caution">{c}</p>)}
          <ol className="ladder" aria-label="Order of calls">
            {pick.order.map((o) => (
              <li key={o.carrier_id} className={`is-${o.state}`}>
                <strong>{o.name}</strong>
                <span className="ladder-rate">{o.rate}</span>
                <span className="ladder-extra">{o.extra ? `+ ${o.extra}` : 'lowest rate'}</span>
                <span className="ladder-until">{o.valid_until ? `good until ${o.valid_until}` : 'no end date'}</span>
                <button aria-pressed={o.state === 'unavailable'} onClick={() => toggle(o.carrier_id)} aria-label={o.state === 'unavailable' ? `${o.name} is available after all` : `${o.name} cannot take it`}>
                  {o.state === 'unavailable' ? 'Available after all' : 'Cannot take it'}
                </button>
              </li>
            ))}
          </ol>
          {pick.aside.length > 0 && <p className="picker-aside"><strong>Left out:</strong> {pick.aside.map((a) => `${a.name} (${a.reason})`).join('; ')}.</p>}
          <p className="muted">{pick.rule}</p>
        </>
      )}
    </section>
  )
}

export function Carriers({ organization }: { organization: string }) {
  const [book, setBook] = useState<Book | null>(null)
  // What the server holds: the order of calls is always about this, never about an edit on its way.
  const [stored, setStored] = useState<{ revision: number; book: Book } | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const [saving, setSaving] = useState(0)
  const [undo, setUndo] = useState<{ says: string; book: Book } | null>(null)
  const [carrier, setCarrier] = useState('')
  const [route, setRoute] = useState({ name: '', currency: 'CAD' as 'CAD' | 'USD' })
  // The newest content and the revision it builds on. Saves run one after another.
  const now = useRef<Book | null>(null)
  const saved = useRef(0)
  const queue = useRef<Promise<void>>(Promise.resolve())

  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])
  const take = useCallback((r: { revision: number; book: CarrierBook }) => {
    saved.current = r.revision; now.current = full(r.book); setBook(now.current); setStored({ revision: r.revision, book: now.current })
  }, [])
  useEffect(() => {
    let live = true
    rememberCompany(organization)
    api.carriers(organization).then((r) => { if (live) take(r) }).catch(fail)
    return () => { live = false }
  }, [organization, take])

  const save = (next: Book) => {
    const before = now.current!
    now.current = next; setBook(next); setSaving((n) => n + 1)
    queue.current = queue.current.then(async () => {
      try {
        const r = await api.saveCarriers(organization, saved.current, next)
        saved.current = r.revision; setStored({ revision: r.revision, book: full(r.book) }); setProblems([])
      } catch (e) {
        fail(e)
        // What was refused does not stay on the screen as if it were saved.
        if (now.current === next) { now.current = before; setBook(before) }
      } finally { setSaving((n) => n - 1) }
    })
  }
  const edit = (change: (b: Book) => Partial<Book>) => { setUndo(null); save({ ...now.current!, ...change(now.current!) }) }
  const remove = (says: string, change: (b: Book) => Partial<Book>) => {
    const before = now.current!
    save({ ...before, ...change(before) }); setUndo({ says, book: before })
  }
  const setRate = (carrier_id: string, route_id: string, amount: string | null, valid_until: string | null) => edit((b) => {
    const others = b.rates.filter((r) => !(r.carrier_id === carrier_id && r.route_id === route_id))
    return { rates: amount === null ? others : [...others, { carrier_id, route_id, amount, valid_until }] }
  })
  const example = book !== null && [...book.carriers, ...book.routes].some((x) => x.example)

  if (!book) return <Shell at="carriers"><p className="muted">{problems.join(' ') || 'Fetching the carriers…'}</p></Shell>
  return (
    <Shell at="carriers">
      <header className="page-head with-actions">
        <div>
          <h1>Who to call first</h1>
          <p className="lede">{organization || 'Maps without a company'}: approved carriers, lowest rate first. When one cannot take the load, the next one moves up.</p>
        </div>
        {example && <button onClick={() => remove('The examples are gone.', (b) => {
          const gone = new Set([...b.carriers, ...b.routes].filter((x) => x.example).map((x) => x.id))
          return { carriers: b.carriers.filter((c) => !gone.has(c.id)), routes: b.routes.filter((r) => !gone.has(r.id)), rates: b.rates.filter((r) => !gone.has(r.carrier_id) && !gone.has(r.route_id)) }
        })}>Remove the examples</button>}
      </header>
      <Problems problems={problems} onDismiss={() => setProblems([])} />
      {undo && <div className="notice" role="status">{undo.says} <button className="link" onClick={() => { save(undo.book); setUndo(null) }}>Undo</button></div>}

      {book.carriers.length === 0 && book.routes.length === 0 && (
        <div className="empty">
          <p><strong>No carriers yet.</strong> Add yours below, or look at a made-up example first.</p>
          <p><button className="primary" onClick={() => api.exampleCarriers(organization).then(take).catch(fail)}>Show me with made-up carriers</button></p>
        </div>
      )}
      {stored && <Picker organization={organization} book={stored.book} revision={stored.revision} />}

      <section className="rates" aria-label="Carriers and rates">
        <h2>Carriers and rates</h2>
        <p className="muted">The whole price of one load. {saving > 0 ? 'Saving…' : (stored?.revision ?? 0) > 0 && 'Everything is saved.'}</p>
        {(book.carriers.length > 0 || book.routes.length > 0) && (
          <div className="rates-scroll">
            <table>
              <thead><tr><th scope="col">Carrier</th><th scope="col">Approved</th>
                {book.routes.map((r) => <th key={r.id} scope="col">{r.name} <span className="muted">{r.currency}</span> <button className="link" aria-label={`Remove route ${r.name}`} onClick={() => remove(`${r.name} and its rates are gone.`, (b) => ({ routes: b.routes.filter((x) => x.id !== r.id), rates: b.rates.filter((x) => x.route_id !== r.id) }))}>remove</button></th>)}
                <th /></tr></thead>
              <tbody>{book.carriers.map((c) => (
                <tr key={c.id}>
                  <th scope="row">{c.name}</th>
                  <td><input type="checkbox" aria-label={`${c.name} is approved`} checked={c.approved ?? false} onChange={(e) => { const approved = e.target.checked; edit((b) => ({ carriers: b.carriers.map((x) => (x.id === c.id ? { ...x, approved } : x)) })) }} /></td>
                  {book.routes.map((r) => <RateCell key={r.id} label={`${c.name}, ${r.name}`} rate={book.rates.find((x) => x.carrier_id === c.id && x.route_id === r.id)} change={(amount, until) => setRate(c.id, r.id, amount, until)} />)}
                  <td><button className="link" aria-label={`Remove ${c.name}`} onClick={() => remove(`${c.name} and its rates are gone.`, (b) => ({ carriers: b.carriers.filter((x) => x.id !== c.id), rates: b.rates.filter((x) => x.carrier_id !== c.id) }))}>remove</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
        <div className="rates-add">
          <form onSubmit={(e) => { e.preventDefault(); if (!carrier.trim()) return; edit((b) => ({ carriers: [...b.carriers, { id: crypto.randomUUID(), name: carrier.trim(), approved: false }] })); setCarrier('') }}>
            <input aria-label="New carrier" value={carrier} onChange={(e) => setCarrier(e.target.value)} placeholder="Carrier name" /><button>Add carrier</button>
          </form>
          <form onSubmit={(e) => { e.preventDefault(); if (!route.name.trim()) return; edit((b) => ({ routes: [...b.routes, { id: crypto.randomUUID(), name: route.name.trim(), currency: route.currency }] })); setRoute({ ...route, name: '' }) }}>
            <input aria-label="New route" value={route.name} onChange={(e) => setRoute({ ...route, name: e.target.value })} placeholder="Where to, such as a city" />
            <select aria-label="Currency of the new route" value={route.currency} onChange={(e) => setRoute({ ...route, currency: e.target.value as 'CAD' | 'USD' })}><option>CAD</option><option>USD</option></select>
            <button>Add route</button>
          </form>
        </div>
        <p className="muted">A new carrier is left out until you tick Approved.</p>
      </section>
    </Shell>
  )
}
