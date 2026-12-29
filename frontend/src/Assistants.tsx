// Connect an AI assistant: one click per assistant, with a manual option for the rest.

import { useCallback, useEffect, useState } from 'react'

import { ApiError, api, type AssistantList } from './api'
import { Problems, Shell } from './Shell'

export function Assistants() {
  const [list, setList] = useState<AssistantList | null>(null)
  const [edits, setEdits] = useState(false)
  const [problems, setProblems] = useState<string[]>([])
  const [done, setDone] = useState<Record<string, string>>({})
  const [copied, setCopied] = useState(false)

  const fail = (e: unknown) => setProblems(e instanceof ApiError ? e.problems : [String(e)])
  const load = useCallback(() => api.assistants().then(setList).catch(fail), [])
  useEffect(() => { load() }, [load])

  if (!list) return <Shell at="assistants"><p className="muted">{problems.join(' ') || 'Checking which assistants are on this computer…'}</p></Shell>

  const connect = async (id: string, after: string) => {
    try { await api.connectAssistant(id, edits); setDone({ ...done, [id]: after }); setProblems([]); await load() } catch (e) { fail(e) }
  }
  const disconnect = async (id: string) => {
    try { await api.disconnectAssistant(id); setDone({ ...done, [id]: '' }); setProblems([]); await load() } catch (e) { fail(e) }
  }
  const manual = JSON.stringify(list.manual, null, 2)

  return (
    <Shell at="assistants">
      <header className="page-head rise">
        <h1>Connect an AI assistant</h1>
        <p className="lede">
          Once connected, an assistant can read your maps and the company view and answer questions about them in
          plain words. It quotes the numbers shown here and never makes up its own. It can never lock a map or
          change a locked one.
        </p>
      </header>

      <div className="assistants-body">
        <p className="notice-plain">
          Whatever an assistant reads is sent to the company that runs it. Connect one only to maps you are allowed to share.
        </p>

        <Problems problems={problems} onDismiss={() => setProblems([])} />
        {!list.available && <p className="problems" role="alert">{list.reason}</p>}

        <label className="check edits-choice">
          <input type="checkbox" checked={edits} onChange={(e) => setEdits(e.target.checked)} />
          <span>
            <strong>Let the assistant edit drafts</strong>
            <span className="muted"> — create maps, add activities and flows. Every change is recorded under its name. Leave off for read-only.</span>
          </span>
        </label>

        <div className="assistant-cards">
          {list.clients.map((c) => (
            <section key={c.id} className="assistant-card" aria-label={c.name}>
              <h2>{c.name}</h2>
              <p className={`assistant-status ${c.connected ? 'on' : ''}`} data-testid={`status-${c.id}`}>
                {!c.installed ? 'Not found on this computer'
                  : !c.connected ? 'Not connected'
                    : c.can_edit === true ? 'Connected, can edit drafts'
                      : c.can_edit === false ? 'Connected, read-only' : 'Connected'}
              </p>
              {c.installed && (
                <div className="row">
                  <button className="primary" disabled={!list.available} onClick={() => connect(c.id, c.after_connecting)}>
                    {c.connected ? (edits ? 'Reconnect with editing' : 'Reconnect read-only') : 'Connect'}
                  </button>
                  {c.connected && <button onClick={() => disconnect(c.id)}>Disconnect</button>}
                </div>
              )}
              {done[c.id] && <p className="assistant-next" role="status">Done. {done[c.id]}</p>}
              {!c.installed && <p className="muted">Install it, then come back to this page. Or use the manual settings below.</p>}
            </section>
          ))}
        </div>

        <details className="manual">
          <summary>Another assistant, or doing it by hand</summary>
          <p>
            Any assistant that can start a local MCP server can use these settings. Add the entry to its MCP
            configuration. This version is read-only; add <code>"VSM_MCP_ALLOW_EDITS": "1"</code> to <code>env</code> to allow editing.
          </p>
          <pre data-testid="manual-settings">{manual}</pre>
          <button onClick={() => { navigator.clipboard?.writeText(manual); setCopied(true) }}>{copied ? 'Copied' : 'Copy settings'}</button>
          <p className="muted">
            ChatGPT and Claude in a web browser cannot start a program on your computer. They need a server on the
            internet with a login, which this platform does not have yet. For those, download a backup from the
            company view and attach the file to your chat.
          </p>
        </details>

        <h2>Things to ask once connected</h2>
        <ul className="asks">
          <li>“Give me an overview of the company’s supply chain. What does everything depend on?”</li>
          <li>“Where should we look first to improve, and how solid is the evidence for each?”</li>
          <li>“Why is the activity ratio incomplete, and what would I need to record to fix it?”</li>
        </ul>
      </div>
    </Shell>
  )
}
