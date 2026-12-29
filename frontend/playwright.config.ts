import { defineConfig } from '@playwright/test'

// End-to-end tests run against the built program as people get it (e2e/start.mjs), with their
// own data folder. Build the pages first: npm run build.
export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:8010', viewport: { width: 1500, height: 950 }, trace: 'retain-on-failure',
  },
  // The second one is for the test that opens the program with its one-time code.
  webServer: [['node e2e/start.mjs', 8010], ['node e2e/start.mjs 8011 data-closed', 8011]].map(([command, port]) => ({
    command: String(command), url: `http://127.0.0.1:${port}/api/health`, reuseExistingServer: false, timeout: 240_000,
  })),
})
