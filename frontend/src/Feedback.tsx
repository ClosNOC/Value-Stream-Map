// The Feedback button. Comments stay on this computer until the person saves them to a file
// and sends that file themselves.

import { useEffect, useRef, useState } from 'react'

import { ApiError, api, type FeedbackItem, type FeedbackKind } from './api'
import { saveFile } from './files'

const KINDS: { id: FeedbackKind; label: string }[] = [
  { id: 'confusing', label: 'This confuses me' }, { id: 'broken', label: 'Something is broken' },
  { id: 'idea', label: 'I have an idea' }, { id: 'good', label: 'I like this' },
]
const KIND = new Map(KINDS.map((k) => [k.id, k.label]))

const asText = (items: FeedbackItem[]) => ['Feedback on Value stream maps', '',
  ...items.flatMap((f) => [`${new Date(f.at).toLocaleString()} | ${f.page} | ${KIND.get(f.kind)}`, f.text, ''])].join('\r\n')

/** `page`: where the person is, in words. It is shown to them before anything is kept. */
export function Feedback({ page }: { page: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [items, setItems] = useState<FeedbackItem[]>([])
  const [kind, setKind] = useState<FeedbackKind>('confusing')
  const [text, setText] = useState('')
  const [says, setSays] = useState('')
  const fail = (e: unknown) => setSays(e instanceof ApiError ? e.problems.join(' ') : String(e))
  const load = () => api.listFeedback().then(setItems).catch(fail)
  const [open, setOpen] = useState(false)
  useEffect(() => { if (open) dialog.current?.showModal() }, [open])

  const keep = async (e: React.FormEvent) => {
    e.preventDefault()
    try { await api.addFeedback(kind, page, text); setText(''); setSays('Kept. Add more any time, then save them all to one file.'); await load() } catch (err) { fail(err) }
  }
  return (
    <>
      <button className="feedback-button" onClick={() => { setSays(''); setOpen(true); load() }}>Feedback</button>
      {open && (
        <dialog ref={dialog} className="feedback" aria-label="Give feedback" onClose={() => setOpen(false)} onKeyDown={(e) => e.stopPropagation()}>
          <form onSubmit={keep}>
            <h2>What do you think?</h2>
            <div className="feedback-kinds" role="group" aria-label="What is it about?">
              {KINDS.map((k) => <button key={k.id} type="button" aria-pressed={kind === k.id} onClick={() => setKind(k.id)}>{k.label}</button>)}
            </div>
            <label className="field"><span className="field-label">In your own words</span>
              <textarea autoFocus rows={4} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} placeholder="I was looking for…" /></label>
            <p className="muted">About this page: {page}</p>
            <div className="home-buttons"><button className="primary" disabled={!text.trim()}>Keep this comment</button><button type="button" onClick={() => dialog.current?.close()}>Close</button></div>
          </form>
          {says && <p role="status">{says}</p>}
          {items.length > 0 && (
            <section aria-label="Your comments">
              <h3>Your comments ({items.length})</h3>
              <ul>{items.map((f) => (
                <li key={f.id}><span><b>{KIND.get(f.kind)}</b>, {f.page}<br />{f.text}</span>
                  <button className="link" aria-label={`Remove: ${f.text}`} onClick={() => api.removeFeedback(f.id).then(load).catch(fail)}>Remove</button></li>
              ))}</ul>
              <button onClick={() => { saveFile('value-stream-maps-feedback.txt', asText(items), 'text/plain'); setSays('Saved to your downloads. Send that file yourself, for example by email.') }}>Save all comments to a file</button>
            </section>
          )}
          <p className="muted">Nothing is sent from here. The file holds only what is listed above, so check it for names or figures you would rather keep.</p>
        </dialog>
      )}
    </>
  )
}
