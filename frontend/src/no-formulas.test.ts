// AC-A16: the front end contains no metric formula. Every number it shows is a
// display string from the server. This check reads the source files.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const dir = join(process.cwd(), 'src')
const files = readdirSync(dir).filter((f) => /\.tsx?$/.test(f) && !f.includes('.test.'))

// Arithmetic on a metric field, or on values taken from one.
const arithmetic = /(lead_time|process_time|percent_complete_accurate|leadTime|processTime|quality)\b[^;\n]*?(\.value|\.percent)\s*[-+*/]/
const reducers = /\.reduce\(/

describe('AC-A16 no metric formulas in the front end', () => {
  for (const file of files) {
    it(file, () => {
      const text = readFileSync(join(dir, file), 'utf8')
      expect(text).not.toMatch(arithmetic)
      expect(text).not.toMatch(reducers)
    })
  }
})
