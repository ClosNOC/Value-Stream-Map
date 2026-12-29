// Connecting an AI assistant from inside the product (AC-C14).
// The test server points at a stand-in settings file, never the real one.

import { expect, test } from './test'
import { existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'

const dir = join(import.meta.dirname, '..', 'test-results', 'data', 'fake-claude')
const config = join(dir, 'claude_desktop_config.json')

test('AC-C14: an assistant is connected and disconnected with one click', async ({ page }) => {
  mkdirSync(dir, { recursive: true })
  rmSync(config, { force: true })
  await page.goto('/')
  await page.getByRole('link', { name: 'Connect an AI assistant' }).click()

  const desktop = page.getByRole('region', { name: 'Claude Desktop' })
  await expect(desktop.getByTestId('status-claude-desktop')).toHaveText('Not connected')
  await expect(page.getByRole('region', { name: 'Claude Code' }).getByTestId('status-claude-code')).toHaveText('Not found on this computer')

  await desktop.getByRole('button', { name: 'Connect', exact: true }).click()
  await expect(desktop.getByTestId('status-claude-desktop')).toHaveText('Connected, read-only')
  await expect(desktop.getByRole('status')).toContainText('Quit Claude Desktop completely and open it again')
  expect(existsSync(config)).toBe(true)
  const entry = JSON.parse(readFileSync(config, 'utf8')).mcpServers['value-stream-maps']
  expect(entry.args).toEqual(['-m', 'vsm.mcp_server.main'])
  expect(entry.env.VSM_MCP_ALLOW_EDITS).toBeUndefined()

  await page.getByLabel(/Let the assistant edit drafts/).check()
  await desktop.getByRole('button', { name: 'Reconnect with editing' }).click()
  await expect(desktop.getByTestId('status-claude-desktop')).toHaveText('Connected, can edit drafts')

  await desktop.getByRole('button', { name: 'Disconnect' }).click()
  await expect(desktop.getByTestId('status-claude-desktop')).toHaveText('Not connected')
  expect(JSON.parse(readFileSync(config, 'utf8')).mcpServers['value-stream-maps']).toBeUndefined()

  await page.getByText('Another assistant, or doing it by hand').click()
  await expect(page.getByTestId('manual-settings')).toContainText('vsm.mcp_server.main')
})
