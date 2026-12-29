// Reading what a person types or pastes. This is text handling only: the values go to the
// server as entered, and every calculation happens there.

export type Unit = 'min' | 'h' | 'day'

const UNIT_WORDS: [RegExp, Unit][] = [
  [/^(m|min|mins|minute|minutes)$/, 'min'],
  [/^(h|hr|hrs|hour|hours)$/, 'h'],
  [/^(d|day|days)$/, 'day'],
]

/** A plain number. Accepts 1,200 and a decimal comma (1,5). */
export function readNumber(text: string): number | null {
  let t = text.trim().replace(/\s/g, '')
  if (/^\d{1,3}(,\d{3})+(\.\d+)?$/.test(t)) t = t.replaceAll(',', '')
  else if (/^\d*,\d+$/.test(t)) t = t.replace(',', '.')
  if (!/^(\d+\.?\d*|\.\d+)$/.test(t)) return null
  return Number(t)
}

/** "30 min", "2h", "1.5 days", or a bare number in the unit given. */
export function readTime(text: string, bare: Unit): { value: number; unit: Unit } | null {
  const m = text.trim().toLowerCase().match(/^([\d.,\s]*\d\.?)\s*([a-z]*)\.?$/)
  if (!m) return null
  const value = readNumber(m[1])
  if (value === null) return null
  if (!m[2]) return { value, unit: bare }
  const unit = UNIT_WORDS.find(([re]) => re.test(m[2]))?.[1]
  return unit ? { value, unit } : null
}

/** "85" or "85%". */
export function readPercent(text: string): number | null {
  const n = readNumber(text.replace(/%\s*$/, ''))
  return n !== null && n <= 100 ? n : null
}

/** A stored number without its long tail of decimals: 6.0833333 is shown as 6.08. */
export function showNumber(n: number | null | undefined): string {
  if (n === null || n === undefined) return ''
  return String(Number(Math.abs(n) >= 1 ? n.toFixed(2) : n.toPrecision(3)))
}

const UNIT_SHOWN: Record<Unit, string> = { min: 'min', h: 'h', day: 'days' }

export function showTime(t: { value: number; unit: Unit } | null | undefined): string {
  if (!t) return ''
  return `${showNumber(t.value)} ${t.unit === 'day' && t.value === 1 ? 'day' : UNIT_SHOWN[t.unit]}`
}

/** What a spreadsheet puts on the clipboard: tabs between cells, quotes around line breaks. */
export function readClipboard(text: string): string[][] {
  const rows: string[][] = [['']]
  let quoted = false
  const t = text.replace(/\r\n?/g, '\n').replace(/\n$/, '')
  for (let i = 0; i < t.length; i++) {
    const row = rows[rows.length - 1]
    const c = t[i]
    if (quoted) {
      if (c === '"' && t[i + 1] === '"') { row[row.length - 1] += '"'; i++ }
      else if (c === '"') quoted = false
      else row[row.length - 1] += c === '\n' ? ' ' : c
    } else if (c === '"' && row[row.length - 1] === '') quoted = true
    else if (c === '\t') row.push('')
    else if (c === '\n') rows.push([''])
    else row[row.length - 1] += c
  }
  return rows.map((r) => r.map((c) => c.trim())).filter((r) => r.some(Boolean))
}
