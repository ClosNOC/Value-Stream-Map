// AC-D4: the workspace performs every operation through the API client.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const dir = join(process.cwd(), 'src')

describe('AC-D4 network access goes through api.ts only', () => {
  for (const file of readdirSync(dir).filter((f) => /\.tsx?$/.test(f) && !f.includes('.test.') && f !== 'api.ts')) {
    it(file, () => {
      const text = readFileSync(join(dir, file), 'utf8')
      expect(text).not.toMatch(/\bfetch\(|XMLHttpRequest|WebSocket\(/)
    })
  }
})
