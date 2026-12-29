import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

import { PAPERS } from './paper'

const css = readFileSync('src/index.css', 'utf8')

function colours(id: string): Record<string, string> {
  const block = css.match(new RegExp(`\\[data-paper='${id}'\\] \\{([^}]*)\\}`))![1]
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/g)].map((m) => [m[1], m[2]]))
}
function light(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
function contrast(a: string, b: string): number {
  const [hi, lo] = [light(a), light(b)].sort((p, q) => q - p)
  return (hi + 0.05) / (lo + 0.05)
}

describe('AC-H13: lines, borders and text stay clear on every background', () => {
  it.each(PAPERS.map((p) => p.id))('%s', (id) => {
    const c = colours(id)
    for (const line of ['line-work', 'line-info', 'line-electronic', 'box-edge', 'pick']) {
      expect(contrast(c[line], c.paper), `${line} on ${id}`).toBeGreaterThanOrEqual(3)
    }
    for (const text of ['on-paper', 'on-paper-2']) expect(contrast(c[text], c.paper), `${text} on ${id}`).toBeGreaterThanOrEqual(4.5)
    for (const back of ['surface', 'surface-2', 'page']) {
      for (const text of ['ink', 'ink-2', 'muted', 'accent', 'warn', 'error', 'ok']) {
        expect(contrast(c[text], c[back]), `${text} on ${back}, ${id}`).toBeGreaterThanOrEqual(4.5)
      }
    }
    for (const [text, back] of [['on-accent', 'accent'], ['ink', 'block'], ['ink-2', 'surface-3'], ['accent', 'accent-soft'], ['warn', 'warn-soft'],
      ['error', 'error-soft'], ['ok', 'ok-soft'], ['extra', 'extra-soft'], ['amber-ink', 'page'], ['ink', 'note']]) {
      expect(contrast(c[text], c[back]), `${text} on ${back}, ${id}`).toBeGreaterThanOrEqual(4.5)
    }
    // Work stands out more than information.
    expect(contrast(c['line-work'], c.paper)).toBeGreaterThan(contrast(c['line-info'], c.paper))
  })
})
