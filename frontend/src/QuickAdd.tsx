// Building a map by typing: a name, Enter, the next name. Each step is connected as it is added.

import { useState } from 'react'

export function QuickAdd({ first, after, onAdd, onTable }: {
  first: boolean
  after: string | null
  onAdd: (name: string) => Promise<boolean>
  onTable: () => void
}) {
  const [name, setName] = useState('')
  return (
    <form className="quick-add" onSubmit={(e) => {
      e.preventDefault()
      const typed = name.trim()
      if (!typed) return
      setName('')
      onAdd(typed).then((ok) => { if (!ok) setName((now) => now || typed) })
    }}>
      <label htmlFor="quick-add">{first ? 'What happens first?' : 'Next step'}</label>
      <input id="quick-add" value={name} autoFocus={first} autoComplete="off"
        placeholder={first ? 'For example: Receive order' : 'Type a name and press Enter'}
        onChange={(e) => setName(e.target.value)} />
      <button disabled={!name.trim()}>Add step</button>
      {after && <span className="muted quick-after">Goes after “{after}”</span>}
      {first && <span className="muted">or <button type="button" className="link" onClick={onTable}>paste a list from Excel</button></span>}
    </form>
  )
}
