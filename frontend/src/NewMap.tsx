// Starting a map with four short answers, or bringing in a file.

import { useEffect, useRef, useState } from 'react'

import { ApiError, api } from './api'
import { bringIn } from './files'
import { Problems, Shell, savedCompany } from './Shell'

export function NewMap({ open }: { open: (versionId: string) => void }) {
  const [companies, setCompanies] = useState<string[]>([])
  const [problems, setProblems] = useState<string[]>([])
  const [form, setForm] = useState({ name: '', request: '', deliverable: '', customer: '', organization: savedCompany() ?? '' })
  const [notes, setNotes] = useState<string[]>([])
  const file = useRef<HTMLInputElement>(null)
  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])
  useEffect(() => { api.listModels().then((all) => setCompanies([...new Set(all.flatMap((m) => m.organization ? [m.organization] : []))].sort())).catch(fail) }, [])

  const create = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      open((await api.createModel(form.name, {
        name: form.name, request: form.request, deliverable: form.deliverable, customer: form.customer,
      }, form.organization.trim())).version_id)
    } catch (err) { fail(err) }
  }
  const importFile = async (f: File | undefined) => {
    if (!f) return
    try {
      const { versionId, notes } = await bringIn(f)
      if (versionId) open(versionId)
      else if (notes.length > 0) setNotes(notes)
      else window.location.hash = '#/companies'
    } catch (err) { fail(err) }
  }
  const ready = form.name && form.request && form.deliverable && form.customer
  return (
    <Shell at="home">
      <header className="page-head">
        <h1>Start a new map</h1>
        <p className="lede">Four short answers are enough. You can change them later.</p>
      </header>
      <Problems problems={problems} onDismiss={() => setProblems([])} />
      {notes.length > 0 && <div className="notice" role="status"><strong>The maps are in.</strong> {notes.join(' ')} <a href="#/companies">Go to the companies</a></div>}
      <section className="start start-page" aria-label="Start a new map">
        <form className="new-map" onSubmit={create}>
          <label className="field"><span className="field-label">Value stream name</span>
            <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Order fulfilment" /></label>
          <label className="field"><span className="field-label">What does the customer request?</span>
            <input value={form.request} onChange={(e) => setForm({ ...form, request: e.target.value })} placeholder="A purchase order" /></label>
          <label className="field"><span className="field-label">What is delivered?</span>
            <input value={form.deliverable} onChange={(e) => setForm({ ...form, deliverable: e.target.value })} placeholder="The delivered order" /></label>
          <label className="field"><span className="field-label">Who is the customer?</span>
            <input value={form.customer} onChange={(e) => setForm({ ...form, customer: e.target.value })} placeholder="Retail customers" /></label>
          <label className="field"><span className="field-label">Which company is it for? <span className="muted">(optional)</span></span>
            <input list="companies" value={form.organization} onChange={(e) => setForm({ ...form, organization: e.target.value })} placeholder={companies[0] ?? 'Company name'} />
            <datalist id="companies">{companies.map((c) => <option key={c} value={c} />)}</datalist></label>
          <button className="primary" disabled={!ready}>Create map</button>
        </form>
        <div className="aside-links">
          <input ref={file} type="file" accept=".json,application/json" hidden onChange={(e) => importFile(e.target.files?.[0])} />
          <p>Have a file from this tool? <button className="link" onClick={() => file.current?.click()}>Bring in a map or a company backup</button></p>
        </div>
      </section>
    </Shell>
  )
}
