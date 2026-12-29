// End-to-end journeys for step 2A, the company view.

import { expect, test, type Page } from './test'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const company = JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures/test-company.vsm-company.json'), 'utf8'))
const inspector = (page: Page) => page.getByRole('complementary', { name: 'Properties' })

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('vsm.size', 'whole'))
})

test.beforeAll(async ({ request }) => {
  // The end-to-end database is shared between runs; load the test company once if it is not there.
  const existing = await (await request.get('/api/company')).json()
  if (!existing.streams.some((s: { name: string }) => s.name === 'Stream B')) {
    expect((await request.post('/api/company/import', { data: company })).status()).toBe(201)
  }
})

test('AC-C11: the dependency matrix shows what relies on a shared system and opens the activity', async ({ page }) => {
  await page.goto('/#/company/Test%20Co')
  const deps = page.getByRole('region', { name: 'Dependencies' })
  await deps.getByRole('button', { name: 'System', exact: true }).click()
  const matrix = page.getByTestId('dependency-matrix')
  await expect(matrix.getByRole('button', { name: 'Shared system', exact: true })).toBeVisible()
  await matrix.getByRole('button', { name: 'Shared system', exact: true }).click()
  const detail = matrix.locator('tr.detail')
  await expect(detail).toContainText('Stream A:')
  await detail.getByRole('button', { name: 'Step A1' }).first().click()
  await expect(inspector(page).getByLabel('Name', { exact: true })).toHaveValue('Step A1')
  await page.getByText('More', { exact: true }).click()
  await page.getByRole('button', { name: 'Dependencies in the company' }).click()
  await expect(page.getByTestId('chain')).toBeVisible()
})

test('AC-C12: a link between two streams is added and removed', async ({ page }) => {
  await page.goto('/#/company/Test%20Co')
  const links = page.getByRole('region', { name: 'Links between streams' })
  await expect(links.getByRole('listitem').first()).toBeVisible() // wait for the page to load
  const before = await links.getByRole('listitem').count()
  await links.getByLabel('From stream', { exact: true }).selectOption({ label: 'Stream B' })
  await links.getByLabel('Link kind').selectOption({ label: 'is part of' })
  await links.getByLabel('To stream', { exact: true }).selectOption({ label: 'Stream A' })
  await links.getByLabel('Link description').fill('End-to-end test link')
  await links.getByRole('button', { name: 'Add link' }).click()
  const added = links.getByRole('listitem').filter({ hasText: 'End-to-end test link' })
  await expect(added).toHaveCount(1)
  await added.getByRole('button', { name: /^Remove link/ }).click()
  await expect(added).toHaveCount(0)
  await expect(links.getByRole('listitem')).toHaveCount(before)
})
