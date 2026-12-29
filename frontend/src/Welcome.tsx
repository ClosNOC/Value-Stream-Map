// The first visit: what this is, and two ways to begin.

import { useRef, useState } from 'react'

import { bringIn } from './files'

export function Welcome({ open, fail, refresh }: { open: (versionId: string) => void; fail: (e: unknown) => void; refresh: () => void }) {
  const file = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const doing = async (what: () => Promise<void>) => { setBusy(true); try { await what() } catch (e) { fail(e) } finally { setBusy(false) } }

  const bring = (f: File | undefined) => f && doing(async () => {
    const { versionId } = await bringIn(f)
    if (versionId) open(versionId); else refresh()
  })
  return (
    <div className="welcome">
      <h1>See where the time goes</h1>
      <p className="lede">A map follows one thing your company does, from the moment a customer asks for it to the moment they have it. It shows how long each step takes, what has to stay, and what you could change.</p>
      <h2>How would you like to begin?</h2>
      <input ref={file} type="file" accept=".json,application/json" hidden aria-label="Company file" onChange={(e) => { bring(e.target.files?.[0]); e.target.value = '' }} />
      <ul className="welcome-ways">
        <li><button disabled={busy} onClick={() => file.current?.click()}><strong>Open a file I was sent</strong><span>Someone gave you a file with maps. It ends in .json.</span></button></li>
        <li><button disabled={busy} onClick={() => { window.location.hash = '#/new' }}><strong>Start my own map</strong><span>Four short answers, then you type the steps.</span></button></li>
      </ul>
      <p className="welcome-private">Your maps stay on this computer. Nothing is sent anywhere unless you connect an AI assistant yourself.</p>
    </div>
  )
}
