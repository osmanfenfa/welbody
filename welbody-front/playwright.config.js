import { defineConfig, devices } from '@playwright/test'

const API_PORT = process.env.E2E_API_PORT || '8011'
const WEB_PORT = 5183

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    // The page fonts come from Google: fail at once instead of waiting on a slow connection.
    launchOptions: { args: ['--host-resolver-rules=MAP fonts.googleapis.com ~NOTFOUND, MAP fonts.gstatic.com ~NOTFOUND'] },
  },
  // E2E_CHANNEL=msedge (or chrome) uses a browser already installed on the machine
  // instead of Playwright's own Chromium download.
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], channel: process.env.E2E_CHANNEL || undefined } }],
  webServer: [
    {
      command: 'node e2e/backend.mjs',
      url: `http://127.0.0.1:${API_PORT}/health`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: { E2E_API_PORT: API_PORT },
    },
    {
      // --bypass-lock: runs beside a developer's own dev server (it uses its own port and backend).
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://localhost:${WEB_PORT}/login`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: { VITE_API_TARGET: `http://127.0.0.1:${API_PORT}` },
    },
  ],
})
