// End-to-end journeys. Each test names the acceptance criteria it
// verifies.

import { expect, test, type Locator, type Page } from './test'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const fiveSteps = JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures/five-steps.vsm.json'), 'utf8'))

// These journeys click boxes all over the map, so they show the whole of it.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('vsm.size', 'whole')
    localStorage.setItem('vsm.details', 'open')
  })
})

/** A map opens on its time; these journeys work on the drawing. */
const toMap = (page: Page) => page.getByRole('tab', { name: 'Map', exact: true }).click()

const palette = (page: Page) => page.getByRole('navigation', { name: 'Palette' })
const inspector = (page: Page) => page.getByRole('complementary', { name: 'Properties' })
const canvas = (page: Page) => page.getByTestId('canvas')
const nodeNamed = (page: Page, name: string) =>
  canvas(page).locator('.react-flow__node').filter({ has: page.getByText(name, { exact: true }) })

/** Run an action that sends operations and wait for the server's answer. */
async function commit(page: Page, action: () => Promise<unknown>) {
  const done = page.waitForResponse((r) => r.url().includes('/operations') && r.request().method() === 'POST')
  await action()
  expect((await done).status()).toBe(200)
}

async function setField(page: Page, label: string, value: string) {
  const field = inspector(page).getByLabel(label, { exact: true })
  if ((await field.inputValue()) === value) return // nothing to change, so nothing is sent
  await field.fill(value)
  await commit(page, () => field.press('Enter'))
}

async function choose(page: Page, label: string, option: string) {
  await commit(page, () => inspector(page).getByLabel(label, { exact: true }).selectOption({ label: option }))
}

async function createMap(page: Page, name: string) {
  await page.goto('/#/new')
  await page.getByLabel('Value stream name').fill(name)
  await page.getByLabel('What does the customer request?').fill('Customer request')
  await page.getByLabel('What is delivered?').fill('Delivered item')
  await page.getByLabel('Who is the customer?').fill('Customer')
  await page.getByRole('button', { name: 'Create map' }).click()
  await expect(palette(page)).toBeVisible()
}

async function importDocument(page: Page, document: unknown) {
  const response = await page.request.post('/api/import', { data: document })
  expect(response.status()).toBe(201)
  await page.goto(`/#/v/${(await response.json()).version_id}`)
  await toMap(page)
  await expect(page.getByTestId('summary-box')).toBeVisible()
  await page.waitForTimeout(400) // let the view finish fitting before measuring positions
}

async function add(page: Page, kind: string, name: string) {
  await commit(page, () => palette(page).getByRole('button', { name: kind, exact: true }).click())
  await expect(inspector(page)).toBeVisible()
  await setField(page, 'Name', name)
  await expect(nodeNamed(page, name)).toBeVisible()
}

/** Put an unconnected step on the map, as dragging does; then fill it in. */
async function dragActivity(page: Page, name: string, at: { x: number; y: number }) {
  await commit(page, () => palette(page).getByRole('button', { name: 'Activity', exact: true }).dragTo(canvas(page), { targetPosition: at }))
  await setField(page, 'Name', name)
}

async function fill(page: Page, lt: string, pt: string, pca: string, extra: { fn?: string; people?: string } = {}) {
  await setField(page, 'Lead time value', lt)
  await setField(page, 'Process time value', pt)
  await setField(page, 'Usable as received (%C&A)', pca)
  if (extra.fn) await setField(page, 'Team', extra.fn)
  if (extra.people) await setField(page, 'People', extra.people)
}

async function select(page: Page, name: string) {
  await nodeNamed(page, name).click({ position: { x: 20, y: 12 } })
  await expect(inspector(page).getByLabel('Name', { exact: true })).toHaveValue(name)
}

async function flow(page: Page, from: string, to: string, type = 'Work') {
  await select(page, from)
  await inspector(page).getByLabel('Flow target').selectOption({ label: to })
  await inspector(page).getByLabel('Flow type').selectOption({ label: type })
  await commit(page, () => inspector(page).getByRole('button', { name: 'Add flow' }).click())
}

const summary = (page: Page) => page.getByTestId('summary-box')

test('AC-E5 AC-A10 AC-P1 AC-Q4: build a five-step map from an empty canvas using only the workspace', async ({ page }) => {
  test.setTimeout(180_000)
  await createMap(page, 'Five steps by hand')
  const rows: [string, string, string, string, string, string][] = [
    ['Step 1', '2', '20', '60', 'Function A', '2'],
    ['Step 2', '1', '15', '70', 'Function B', '4'],
    ['Step 3', '6', '90', '80', 'Function C', '6'],
    ['Step 4', '1.5', '45', '98', 'Function D', '3'],
    ['Step 5', '1.5', '30', '96', 'Function E', '5'],
  ]
  for (const [name, lt, pt, pca, fn, people] of rows) {
    // Each step joins the flow by itself, between the last one and the customer.
    await add(page, 'Activity', name)
    await fill(page, lt, pt, pca, { fn, people })
  }
  await add(page, 'Information system', 'System 1')
  await add(page, 'Information system', 'System 2')
  await flow(page, 'Step 1', 'System 1', 'Information')
  await flow(page, 'System 1', 'Step 2', 'Information')
  await flow(page, 'Step 3', 'System 2', 'Information')
  await flow(page, 'System 2', 'Step 5', 'Information')

  for (const value of ['12 days', '200 min', '3.5%', '31.6%']) await expect(summary(page)).toContainText(value)
  await expect(page.getByTestId('issue')).toHaveCount(0)

  // AC-A10: an edit updates the dependent values without a reload.
  await select(page, 'Step 3')
  await setField(page, 'Lead time value', '1')
  await expect(summary(page)).toContainText('7 days')
  await expect(page.getByTestId('metric-TOTAL_LT')).toContainText('7 days')

  // AC-P1: the model is restored unchanged in another session.
  await page.reload()
  await toMap(page)
  await expect(summary(page)).toContainText('7 days')
  await expect(nodeNamed(page, 'Step 5')).toBeVisible()
})

test('AC-E1 AC-E2: drag a node from the palette and connect two nodes by dragging', async ({ page }) => {
  await createMap(page, 'Drag and drop')
  await commit(page, () => palette(page).getByRole('button', { name: 'Activity', exact: true })
    .dragTo(canvas(page), { targetPosition: { x: 300, y: 250 } }))
  await setField(page, 'Name', 'Enter order')
  await commit(page, () => palette(page).getByRole('button', { name: 'Activity', exact: true })
    .dragTo(canvas(page), { targetPosition: { x: 700, y: 250 } }))
  await setField(page, 'Name', 'Ship order')

  const from = nodeNamed(page, 'Enter order')
  const to = nodeNamed(page, 'Ship order')
  await from.hover()
  const start = (await from.locator('.react-flow__handle-right').boundingBox())!
  const end = (await to.locator('.react-flow__handle-left').boundingBox())!
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2)
  await page.mouse.down()
  await page.mouse.move(end.x - 30, end.y + end.height / 2, { steps: 8 })
  const done = page.waitForResponse((r) => r.url().includes('/operations'))
  await page.mouse.move(end.x + end.width / 2, end.y + end.height / 2, { steps: 4 })
  await page.mouse.up()
  expect((await done).status()).toBe(200)
  await expect(canvas(page).locator('.react-flow__edge')).toHaveCount(1)
})

test('AC-E6 AC-A3: a map with a parallel section and a branching section', async ({ page }) => {
  test.setTimeout(120_000)
  await createMap(page, 'Parallel and branching')
  const steps: [string, string, string, string, number, number][] = [
    ['Open case', '1', '60', '100', 120, 200], ['Check credit', '2', '120', '90', 330, 120],
    ['Check stock', '3', '30', '80', 330, 300], ['Confirm order', '1', '60', '100', 540, 200],
  ]
  for (const [name, lt, pt, pca, x, y] of steps) {
    await dragActivity(page, name, { x, y })
    await fill(page, lt, pt, pca)
  }
  await flow(page, 'Customer', 'Open case')
  await flow(page, 'Open case', 'Check credit')
  await flow(page, 'Open case', 'Check stock')
  await flow(page, 'Check credit', 'Confirm order')
  await flow(page, 'Check stock', 'Confirm order')
  await flow(page, 'Confirm order', 'Customer')
  await select(page, 'Open case')
  await choose(page, 'Outgoing work', 'All paths (parallel)')
  await select(page, 'Confirm order')
  await choose(page, 'Incoming work', 'Waits for all')

  await expect(summary(page)).toContainText('End-to-end lead time (graph-derived)')
  for (const value of ['5 days', '270 min', '6.3%', '72.0%']) await expect(summary(page)).toContainText(value)

  // Turn the same split into a branch: one path is taken, by share.
  await select(page, 'Open case')
  await choose(page, 'Outgoing work', 'One path (branching)')
  await expect(page.getByTestId('issue').filter({ hasText: 'not every outgoing flow has a share' })).toBeVisible()
})

test('AC-V1 AC-V2: the conventional map of five steps', async ({ page }) => {
  await importDocument(page, fiveSteps)
  await expect(page.getByTestId('title-block')).toContainText('Map Co')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(5)
  const p3 = nodeNamed(page, 'Step 3')
  for (const text of ['Function C', '6 days', '90 min', '80.0%']) await expect(p3).toContainText(text)
  await expect(nodeNamed(page, 'Customer')).toBeVisible()
  await expect(nodeNamed(page, 'System 1')).toBeVisible()
  await expect(nodeNamed(page, 'System 2')).toBeVisible()
  for (const queue of ['2 item', '30 item', '12 item']) await expect(canvas(page).getByText(queue, { exact: true })).toBeVisible()
  await expect(canvas(page).locator('.flow-InformationFlow')).toHaveCount(4)
  await expect(canvas(page).getByTestId('timeline-step')).toHaveCount(5)
  for (const value of ['12 days', '200 min', '3.5%', '31.6%']) await expect(summary(page)).toContainText(value)
})

test('AC-E9: automatic layout leaves no activities overlapping', async ({ page }) => {
  await importDocument(page, fiveSteps)
  const boxes = await canvas(page).getByTestId('activity-node').evaluateAll((els) =>
    els.map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom] }))
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      const [a, b] = [boxes[i], boxes[j]]
      expect(a[2] <= b[0] || b[2] <= a[0] || a[3] <= b[1] || b[3] <= a[1]).toBe(true)
    }
  }
})

test('AC-E10: a manual position survives a reload and later edits', async ({ page }) => {
  await importDocument(page, fiveSteps)
  const node = nodeNamed(page, 'Step 2')
  const before = (await node.boundingBox())!
  const saved = page.waitForResponse((r) => r.url().includes('/view-state/') && r.request().method() === 'PUT')
  await page.mouse.move(before.x + 30, before.y + 14)
  await page.mouse.down()
  await page.mouse.move(before.x + 30, before.y + 114, { steps: 6 })
  await page.mouse.up()
  await saved
  expect((await node.boundingBox())!.y - before.y).toBeGreaterThan(40)
  // The place on the map itself: unlike a place on the screen, it does not depend on the zoom.
  const place = (name: string) => nodeNamed(page, name)
    .evaluate((e) => (e.closest('.react-flow__node') as HTMLElement).style.transform)
  const moved = await place('Step 2')
  expect(moved).toContain('translate(')

  await select(page, 'Step 5')
  await setField(page, 'Process time value', '20')
  await page.reload()
  await toMap(page)
  await expect(node).toBeVisible()
  await page.waitForTimeout(400)
  expect(await place('Step 2')).toBe(moved)
  expect(await place('Step 1')).not.toBe(moved)
})

test('AC-I2 AC-I7 AC-I1: an issue leads to its entity and can be acknowledged with a reason', async ({ page }) => {
  await createMap(page, 'Issues')
  await add(page, 'Activity', 'Order entry')
  await fill(page, '1', '600', '90')
  await page.getByText('More', { exact: true }).click()
  await page.getByRole('button', { name: 'Map settings' }).click()
  await expect(inspector(page).getByRole('heading', { name: 'Map settings' })).toBeVisible()

  const naming = page.getByTestId('issue').filter({ hasText: 'does not read as verb plus noun' })
  await expect(naming).toContainText('From the book · CH2 p.7')
  await naming.getByRole('button', { name: /does not read as verb plus noun/ }).click()
  await expect(inspector(page).getByLabel('Name', { exact: true })).toHaveValue('Order entry')

  await expect(page.getByTestId('issue').filter({ hasText: 'process time is greater than lead time' })).toBeVisible()
  await naming.getByRole('button', { name: 'Accept as it is' }).click()
  await naming.getByLabel('Reason').fill('Company standard name')
  await naming.getByRole('button', { name: 'Save' }).click()
  await expect(naming).toContainText('Accepted by local: Company standard name')
})

test('AC-A9: a user opens the explanation of a metric', async ({ page }) => {
  await importDocument(page, fiveSteps)
  await page.getByTestId('metric-ACTIVITY_RATIO').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Total process time / total lead time x 100')
  await expect(dialog).toContainText('8 hours per day')
  await expect(dialog).toContainText('This is not a value-added ratio')
  await expect(dialog).toContainText('From the book’s figures · FIG 1.2, FIG 1.4')
})

test('AC-E12 AC-E4 AC-E3: undo and redo an edit; delete a node with its flows', async ({ page }) => {
  await importDocument(page, fiveSteps)
  await select(page, 'Step 4')
  await setField(page, 'Name', 'Review order')
  await expect(nodeNamed(page, 'Review order')).toBeVisible()
  await commit(page, () => page.getByRole('button', { name: 'Undo' }).click())
  await expect(nodeNamed(page, 'Step 4')).toBeVisible()
  await commit(page, () => page.getByRole('button', { name: 'Redo' }).click())
  await expect(nodeNamed(page, 'Review order')).toBeVisible()

  const edges = await canvas(page).locator('.react-flow__edge').count()
  await select(page, 'Review order')
  await commit(page, () => inspector(page).getByRole('button', { name: 'Delete' }).click())
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(4)
  await expect(canvas(page).locator('.react-flow__edge')).toHaveCount(edges - 2)
})

test('AC-P2 AC-P3: a published version is read-only and is edited as a new draft', async ({ page }) => {
  await importDocument(page, fiveSteps)
  await page.locator('.more > summary').click()
  await page.getByRole('button', { name: 'Lock this version' }).click()
  await expect(page.getByText('Version 1 · locked')).toBeVisible()
  await select(page, 'Step 1')
  await expect(inspector(page).getByLabel('Name', { exact: true })).toBeDisabled()
  await expect(palette(page).getByRole('button', { name: 'Activity', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: 'Edit as new draft' }).click()
  await expect(page.getByText('Version 2 · draft')).toBeVisible()
  await toMap(page)
  await select(page, 'Step 1')
  await expect(inspector(page).getByLabel('Name', { exact: true })).toBeEnabled()
})
