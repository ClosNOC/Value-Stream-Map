// Building and reading a map the everyday way.
// These run at a laptop's size, with the settings a new user has.

import { expect, test, type Page } from './test'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

test.use({ viewport: { width: 1366, height: 768 } })

const more = async (page: Page, what: string) => { await page.locator('.more > summary').click(); await page.locator('.more-menu').getByRole('button', { name: what }).click() }
const canvas = (page: Page) => page.getByTestId('canvas')
const box = (page: Page, name: string) =>
  canvas(page).locator('.react-flow__node').filter({ has: page.getByText(name, { exact: true }) })
const row = (page: Page, name: string) => page.getByTestId('step-row').filter({ has: page.getByLabel(`Step, ${name}`, { exact: true }) })

async function newMap(page: Page) {
  await page.goto('/#/new')
  await page.getByLabel('Value stream name').fill('Usability journey')
  await page.getByLabel('What does the customer request?').fill('An order')
  await page.getByLabel('What is delivered?').fill('The goods')
  await page.getByLabel('Who is the customer?').fill('Retailers')
  await page.getByRole('button', { name: 'Create map' }).click()
}

async function type(page: Page, ...names: string[]) {
  const next = page.locator('#quick-add')
  for (const name of names) { await next.fill(name); await next.press('Enter') }
}

async function paste(page: Page, label: string, text: string) {
  await page.getByLabel(label, { exact: true }).evaluate((el, data) => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', data)
    el.dispatchEvent(new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }))
  }, text)
}

const zoom = (page: Page) => page.locator('.react-flow__viewport').evaluate((el) => new DOMMatrix(getComputedStyle(el).transform).a)

test('AC-H1 AC-H2 AC-H3: a new map is built by typing, and a step is inserted on a line', async ({ page }) => {
  await newMap(page)
  await expect(box(page, 'Retailers')).toBeVisible()
  await expect(page.getByLabel('What happens first?')).toBeFocused()
  // Typed faster than the server answers: the order must still hold.
  await type(page, 'Receive order', 'Pick goods', 'Ship goods')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(3)
  await expect(canvas(page).locator('.react-flow__edge')).toHaveCount(4)
  await expect(page.locator('#quick-add')).toBeFocused()
  await expect(page.getByText('Goes after “Ship goods”')).toBeVisible()
  await expect(page.getByText('All changes saved')).toBeVisible()

  await page.getByRole('button', { name: 'Insert a step between Pick goods and Ship goods' }).click()
  const name = page.getByRole('complementary', { name: 'Properties' }).getByLabel('Name', { exact: true })
  await expect(name).toBeFocused()
  await page.keyboard.type('Pack goods')
  await page.keyboard.press('Enter')
  await expect(box(page, 'Pack goods')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Insert a step between Pack goods and Ship goods' })).toBeAttached()

  await page.keyboard.press('Escape')
  await expect(page.getByRole('complementary', { name: 'Properties' })).toHaveCount(0)
})

test('AC-H4: the table edits the same map with the keyboard', async ({ page }) => {
  await newMap(page)
  await type(page, 'Receive order', 'Ship goods')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(2)
  await page.getByRole('tab', { name: 'Table' }).click()
  await page.getByLabel('Lead time, Receive order').fill('2 h')
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('Lead time, Ship goods')).toBeFocused()
  await page.keyboard.type('soon')
  await page.keyboard.press('Enter')
  await expect(row(page, 'Ship goods').getByRole('alert')).toContainText('“soon” is not a time')
  await page.getByLabel('Lead time, Ship goods').fill('3h')
  await page.keyboard.press('Enter')
  await page.getByLabel('Team, Ship goods').fill('Warehouse')
  await page.keyboard.press('Tab')
  await expect(page.getByTestId('time-line')).toContainText('5 h from start to finish')
  await page.getByLabel('New step').fill('Send invoice')
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('step-row')).toHaveCount(3)

  await page.getByRole('tab', { name: 'Map', exact: true }).click()
  await expect(box(page, 'Ship goods')).toContainText('Warehouse')
  await expect(box(page, 'Ship goods')).toContainText('3 h')
})

test('AC-H5: rows pasted from Excel become connected steps, and one undo takes them back', async ({ page }) => {
  await newMap(page)
  await page.getByRole('button', { name: 'paste a list from Excel' }).click()
  await paste(page, 'New step', 'Step\tTeam\tLead time (h)\tProcess time (min)\nReceive order\tSales\t4\t10\nPick goods\tWarehouse\t6\t45\nShip goods\tWarehouse\tsoon\t30\n')
  await expect(page.getByTestId('step-row')).toHaveCount(3)
  await expect(page.getByLabel('Lead time, Pick goods')).toHaveValue('6 h')
  await expect(page.getByLabel('Process time, Pick goods')).toHaveValue('45 min')
  const note = page.locator('.table-note')
  await expect(note).toContainText('added 3 steps')
  await expect(note).toContainText('Ship goods: “soon” is not a time')
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByTestId('step-row')).toHaveCount(0)
  await page.getByRole('button', { name: 'Redo' }).click()
  await expect(page.getByTestId('step-row')).toHaveCount(3)
})

test('AC-H7: the step panel shows the basics, and the rest on request', async ({ page }) => {
  await newMap(page)
  await type(page, 'Receive order')
  const panel = page.getByRole('complementary', { name: 'Properties' })
  await expect(panel.getByLabel('Name', { exact: true })).toBeVisible()
  await expect(panel.getByLabel('Lead time value')).toBeVisible()
  await expect(panel.getByLabel('Risk level')).toBeHidden()
  await expect(panel.getByLabel('Outgoing work')).toHaveCount(0) // nothing branches here
  await panel.getByText('More about this step').click()
  await expect(panel.getByLabel('Risk level')).toBeVisible()
  await panel.getByLabel('Lead time value').fill('90 min')
  await page.keyboard.press('Enter')
  await expect(box(page, 'Receive order')).toContainText('90 min')
  await panel.getByRole('button', { name: 'Close' }).click()
  await expect(panel).toHaveCount(0)
})

test('AC-H9 AC-H10: a map opens on where its time goes, and a missing time is typed in place', async ({ page }) => {
  await newMap(page)
  await type(page, 'Receive order', 'Pick goods', 'Ship goods')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(3)
  await page.reload()
  await expect(page.getByTestId('overview')).toContainText('No times are recorded yet')
  await page.getByRole('tab', { name: 'Time', exact: true }).click()
  const story = page.getByTestId('time-story')
  await expect(story).toContainText('No times are recorded yet')
  const time = async (step: string, text: string) => {
    await story.getByLabel(`How long does ${step} take?`).fill(text)
    await page.keyboard.press('Enter')
  }
  await time('Receive order', '1 h')
  await expect(story).toContainText('At least 1 h from start to finish')
  await expect(story).toContainText('2 steps have no time yet')
  await time('Pick goods', 'ages')
  await expect(story.getByRole('alert')).toContainText('“ages” is not a time')
  await time('Pick goods', '3 h')
  await time('Ship goods', '1 h')
  await expect(story).toContainText('5 h from start to finish. Pick goods takes 3 h of it, 60.0%')
  // The bars follow each other in time.
  const bars = await story.locator('.story-bar').evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.right] }))
  expect(Math.abs(bars[1][0] - bars[0][1])).toBeLessThan(2)
  expect(Math.abs(bars[2][0] - bars[1][1])).toBeLessThan(2)
})

test('AC-H11: going between today and improved keeps the tab', async ({ page }) => {
  await newMap(page)
  await type(page, 'Receive order', 'Ship goods')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(2)
  await page.reload()
  await page.getByRole('tab', { name: 'Time', exact: true }).click()
  await page.getByRole('button', { name: 'Design the improved version' }).click()
  const pair = page.getByRole('group', { name: 'Today or improved' })
  await expect(pair.getByRole('button', { name: 'Improved' })).toHaveAttribute('aria-pressed', 'true')
  for (const tab of ['Table', 'Map', 'Time']) {
    await page.getByRole('tab', { name: tab, exact: true }).click()
    for (const to of ['Today', 'Improved']) {
      await pair.getByRole('button', { name: to }).click()
      await expect(pair.getByRole('button', { name: to })).toHaveAttribute('aria-pressed', 'true')
      await expect(page.getByRole('tab', { selected: true })).toHaveText(tab)
    }
  }
})

test('AC-H13: the background is chosen in the menu, the lines follow, and it is remembered', async ({ page }) => {
  await newMap(page)
  await type(page, 'Receive order', 'Ship goods')
  await expect(canvas(page).locator('.line-head').first()).toBeVisible()
  const look = () => page.evaluate(() => ({
    paper: getComputedStyle(document.querySelector('.canvas')!).backgroundColor,
    bar: getComputedStyle(document.querySelector('.topbar')!).backgroundColor,
    box: getComputedStyle(document.querySelector('.node.activity')!).backgroundColor,
    line: getComputedStyle(document.querySelector('.react-flow__edge-path')!).stroke,
    border: getComputedStyle(document.querySelector('.node.customer .customer-body')!).borderBottomColor,
  }))
  const white = await look()
  expect(white.paper).toBe('rgb(255, 255, 255)')
  await page.getByText('More', { exact: true }).click()
  await page.getByRole('group', { name: 'Background' }).getByRole('button', { name: 'Dark' }).click()
  const dark = await look()
  for (const part of ['paper', 'bar', 'box', 'line', 'border'] as const) await expect.poll(async () => (await look())[part]).not.toBe(white[part])
  const settled = await look()
  for (const part of ['paper'] as const) expect(dark[part]).not.toBe(white[part])
  await page.reload()
  await page.getByRole('tab', { name: 'Map', exact: true }).click()
  await expect(canvas(page).locator('.line-head').first()).toBeVisible()
  await expect.poll(look).toEqual(settled)
})

const storyRow = (page: Page, name: string) => page.getByTestId('story-row').filter({ has: page.getByRole('button', { name }) }).first()

// These three share the sample map, in this order.
test('AC-H23 AC-H27: a change made somewhere else is never lost', async ({ page }) => {
  await newMap(page)
  await type(page, 'Take order', 'Ship order')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(2)
  const version = page.url().match(/#\/v\/([0-9a-f]+)/)![1]
  const elsewhere = (...operations: object[]) => page.request.post(`/api/versions/${version}/operations`, { data: { operations } })
  const step = (id: string, name: string) => ({ op: 'add_node', node: { id, type: 'Activity', name } })
  await elsewhere(step('x1', 'Check credit'))
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByRole('alert')).toContainText('also changed somewhere else')
  // The page now shows the latest map, with both changes.
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(3)
  // An edit to another part goes in beside the change it had not seen, and the page says so.
  await elsewhere(step('x2', 'Print label'))
  await type(page, 'Send invoice')
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(5)
  await expect(page.getByText('You now see both changes.')).toBeVisible()
  // Only that edit can be undone, and undoing it keeps the other change.
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(4)
  await expect(page.getByRole('button', { name: 'Undo' })).toBeDisabled()
  // The same thing changed in both places: the other value stays, and the page explains.
  await canvas(page).getByText('Check credit').dispatchEvent('click')
  await elsewhere({ op: 'update_node', id: 'x1', changes: { name: 'Check credit limit' } })
  const name = page.getByRole('textbox', { name: 'Name', exact: true })
  await name.fill('Check the bank')
  await name.press('Enter')
  await expect(page.getByRole('alert')).toContainText('the same thing was changed')
  await expect(canvas(page).getByText('Check credit limit')).toBeVisible()
  // Coming back to the window shows what happened meanwhile.
  await elsewhere(step('x3', 'Call customer'))
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect(canvas(page).getByText('Call customer')).toBeVisible()
})

test('AC-H23: quick undos each go one step back', async ({ page }) => {
  await newMap(page)
  for (const name of ['One', 'Two', 'Three']) {
    await type(page, name)
    await expect(canvas(page).getByText(name, { exact: true })).toBeVisible()
  }
  await page.route('**/operations', async (r) => { await new Promise((f) => setTimeout(f, 300)); await r.continue() })
  const undo = page.getByRole('button', { name: 'Undo' })
  await undo.evaluate((b: HTMLButtonElement) => { b.click(); b.click() })
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(1)
  const redo = page.getByRole('button', { name: 'Redo' })
  await redo.evaluate((b: HTMLButtonElement) => { b.click(); b.click() })
  await expect(canvas(page).getByTestId('activity-node')).toHaveCount(3)
  await expect(redo).toBeDisabled()
})

test('AC-H28: a map is archived after one question, and brought back', async ({ page }) => {
  const made = await (await page.request.post('/api/models', { data: { name: 'Old trial', organization: 'Archive Co', place_customer: true, value_stream: { name: 'Old trial', request: 'r', deliverable: 'd', customer: 'c' } } })).json()
  await page.goto(`/#/v/${made.version_id}`)
  const more = async () => { await page.locator('.more > summary').click(); await page.getByRole('button', { name: 'Archive this map' }).click() }
  await more()
  const ask = page.getByRole('group', { name: 'Archive this map?' })
  await ask.getByRole('button', { name: 'Keep it' }).click()
  await expect(ask).toHaveCount(0)
  await more()
  await ask.getByRole('button', { name: 'Archive', exact: true }).click()
  await page.getByRole('link', { name: /^Archived maps/ }).click()
  const entry = page.getByRole('listitem').filter({ hasText: 'Old trial' })
  await entry.getByRole('button', { name: 'Look at it' }).click()
  await expect(page.getByText('This map is in the archive')).toBeVisible()
  await page.goto('/#/archive')
  await entry.getByRole('button', { name: 'Bring back Old trial' }).click()
  await page.getByRole('link', { name: 'Go to Archive Co' }).click()
  await expect(page.getByTestId('journey-card').filter({ hasText: 'Old trial' })).toBeVisible()
})
