// Every test opens the program with the key that e2e/start.mjs got from it.
import { test as base } from '@playwright/test'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const file = join(import.meta.dirname, '..', 'test-results', 'data', 'key')
async function key() {
  for (let i = 0; i < 100 && !existsSync(file); i++) await new Promise((done) => setTimeout(done, 200))
  return readFileSync(file, 'utf8')
}

export const test = base.extend({
  extraHTTPHeaders: async ({}, use) => use({ 'X-VSM-Key': await key() }),
  storageState: async ({}, use) => use({ cookies: [], origins: [{ origin: 'http://127.0.0.1:8010', localStorage: [{ name: 'vsm.key', value: await key() }] }] }),
})
export { expect, type Page } from '@playwright/test'
