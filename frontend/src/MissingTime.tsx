import { useState } from 'react'

/** A place to type a time where one is missing. */
export function MissingTime({ id, name, onTime, placeholder = 'How long? e.g. 2 h' }: {
  id: string
  name: string
  onTime: (id: string, text: string) => Promise<string | null>
  placeholder?: string
}) {
  const [text, setText] = useState('')
  const [wrong, setWrong] = useState<string | null>(null)
  const commit = async () => { if (text.trim()) setWrong(await onTime(id, text)) }
  return (
    <span className="story-missing">
      <input value={text} aria-label={`How long does ${name || 'this step'} take?`} placeholder={placeholder}
        aria-invalid={wrong ? true : undefined} autoComplete="off"
        onChange={(e) => setText(e.target.value)} onBlur={commit}
        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }} />
      {wrong && <span className="field-wrong" role="alert">{wrong}</span>}
    </span>
  )
}
