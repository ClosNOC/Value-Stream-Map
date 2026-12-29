// What someone sees the first time. Runs first, while there are no maps yet.

import { expect, test } from './test'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const sent = JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures/five-steps.vsm.json'), 'utf8'))

test.describe('the first visit', () => {
  test.use({ viewport: { width: 1366, height: 768 } })

  test('two ways to begin, and nothing leaves the computer', async ({ page }) => {
    const wrong: string[] = []
    page.on('console', (m) => { if (m.type() === 'error') wrong.push(m.text()) })
    page.on('request', (r) => { if (!r.url().startsWith('http://127.0.0.1:8010') && !r.url().startsWith('data:') && !r.url().startsWith('blob:')) wrong.push(`left the computer: ${r.url()}`) })
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('See where the time goes')
    await expect(page.getByRole('link', { name: 'Carriers' })).toHaveCount(0) // nothing to show there yet
    await expect(page.locator('.welcome-ways button')).toHaveCount(2)
    await page.getByRole('button', { name: /^Start my own map/ }).click()
    await expect(page.getByLabel('Value stream name')).toBeVisible()
    expect(wrong).toEqual([])
  })

  test('a file that was sent opens, and a wrong file is explained', async ({ page }) => {
    await page.goto('/')
    const file = page.getByLabel('Company file')
    await file.setInputFiles({ name: 'x.json', mimeType: 'application/json', buffer: Buffer.from('hello') })
    await expect(page.getByRole('alert')).toContainText('That file could not be read')
    await file.setInputFiles({ name: 'sent.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(sent)) })
    await expect(page.getByTestId('overview')).toBeVisible()
    for (const m of await (await page.request.get('/api/models')).json()) await page.request.post(`/api/models/${m.id}/archive`)
  })
})

test('the start file opens it once, and nobody else gets in', async ({ browser }) => {
  const at = 'http://127.0.0.1:8011'
  const code = readFileSync(join(import.meta.dirname, '..', 'test-results', 'data-closed', 'code'), 'utf8')
  const fresh = () => browser.newContext({ storageState: { cookies: [], origins: [] }, extraHTTPHeaders: {} })
  const closed = 'Please open it from its start file'
  const stranger = await (await fresh()).newPage()
  await stranger.goto(at)
  await expect(stranger.getByRole('heading')).toHaveText(closed)
  const mine = await fresh()
  const page = await mine.newPage()
  await page.goto(`${at}/#code=${code}`)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('See where the time goes')
  expect(page.url()).toBe(`${at}/`) // the code is gone from the address
  // A second tab and a reload work. The key is in no cookie, so no other port ever receives it.
  const second = await mine.newPage()
  await second.goto(at)
  await expect(second.getByRole('heading', { level: 1 })).toHaveText('See where the time goes')
  expect(await mine.cookies()).toEqual([])
  await stranger.goto('about:blank')
  await stranger.goto(`${at}/#code=${code}`)
  await expect(stranger.getByRole('heading')).toHaveText(closed)
})

test('feedback is kept, saved to a file, and never sent', async ({ page }) => {
  await page.goto('/#/assistants')
  await page.getByRole('button', { name: 'Feedback' }).click()
  const box = page.getByRole('dialog', { name: 'Give feedback' })
  await expect(box).toContainText('About this page: Connect an AI assistant')
  await box.getByRole('button', { name: 'I have an idea' }).click()
  await box.getByLabel('In your own words').fill('Show me <b>less</b> text')
  await box.getByRole('button', { name: 'Keep this comment' }).click()
  await expect(box.getByRole('listitem')).toContainText('Show me <b>less</b> text')
  const [download] = await Promise.all([page.waitForEvent('download'), box.getByRole('button', { name: 'Save all comments to a file' }).click()])
  expect(readFileSync(await download.path(), 'utf8')).toMatch(/Connect an AI assistant \| I have an idea\r\nShow me <b>less<\/b> text/)
  await box.getByRole('button', { name: /^Remove/ }).click()
  await expect(box.getByRole('listitem')).toHaveCount(0)
})
