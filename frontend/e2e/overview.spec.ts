// The whole map as one picture (AC-H18).

import { expect, test, type Page } from './test'

test.use({ viewport: { width: 1366, height: 768 } })

/** Words and circles that touch, or that leave the picture sideways. */
const clashes = (page: Page) => page.getByTestId('overview').evaluate((root) => {
  const all = [...root.querySelectorAll('.ov-circle, .ov-words strong, .ov-name, .ov-words em, .ov-inside, .ov-end span, .ov-end p, .ov-value li')]
    .map((el) => { const r = document.createRange(); r.selectNodeContents(el); return { name: el.textContent || 'circle', r: el.matches('.ov-circle, .ov-inside, .ov-end span') ? el.getBoundingClientRect() : r.getBoundingClientRect() } })
  const out = all.filter((b) => b.r.left < 0 || b.r.right > innerWidth).map((b) => `off: ${b.name}`)
  all.forEach((a, i) => all.slice(i + 1).forEach((b) => {
    if (a.r.left < b.r.right - 2 && b.r.left < a.r.right - 2 && a.r.top < b.r.bottom - 6 && b.r.top < a.r.bottom - 6) out.push(`${a.name} | ${b.name}`)
  }))
  return out
})

test('AC-H19: a new map asks which steps add value, and the value builds up', async ({ page }) => {
  await page.goto('/#/new')
  await page.getByLabel('Value stream name').fill('Value journey')
  await page.getByLabel('What does the customer request?').fill('An order')
  await page.getByLabel('What is delivered?').fill('The goods')
  await page.getByLabel('Who is the customer?').fill('Retailers')
  await page.getByRole('button', { name: 'Create map' }).click()
  for (const name of ['Bake bread', 'Ship bread']) { await page.locator('#quick-add').fill(name); await page.locator('#quick-add').press('Enter') }
  await expect(page.getByTestId('activity-node')).toHaveCount(2)
  await page.getByRole('tab', { name: 'Table' }).click()
  for (const [step, lead, work] of [['Bake bread', '4 h', '2 h'], ['Ship bread', '4 h', '1 h']]) {
    const row = page.getByTestId('step-row').filter({ has: page.getByLabel(`Step, ${step}`, { exact: true }) })
    for (const [what, text] of [['Lead time', lead], ['Process time', work]]) {
      const cell = row.getByLabel(new RegExp(`^${what}`, 'i'))
      await cell.fill(text); await cell.press('Tab')
    }
  }
  await page.getByRole('tab', { name: 'Overview' }).click()
  const view = page.getByTestId('overview')
  await expect(view).toContainText('no step is marked yet')
  await view.getByRole('button', { name: 'Yes', exact: true }).click()
  await expect(view.getByTestId('value-strip')).toContainText('At least 2 hours adds value for the customer, out of 8 hours')
  await view.getByRole('button', { name: 'A part' }).click()
  await view.getByLabel('How much of Ship bread adds value?').fill('30 min')
  await page.keyboard.press('Enter')
  await expect(view.getByTestId('value-strip')).toContainText('2.5 hours adds value for the customer, out of 8 hours: 31.3%')
  await expect(view.getByRole('group', { name: /add value/ })).toHaveCount(0)
})
