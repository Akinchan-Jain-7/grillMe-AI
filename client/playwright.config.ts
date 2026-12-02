import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end journeys against the full Docker stack (fake AI provider, no cost).
 * Start it first:  docker compose up --build -d --wait
 *                  docker compose exec server python -m scripts.ingest
 *                  docker compose exec server python -m scripts.seed_demo
 * Then:            npm run e2e
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false, // journeys share one database and the demo account
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:5173',
    trace: 'off',
    screenshot: 'only-on-failure',
    launchOptions: {
      // a fake microphone for the live interview journey
      args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'],
    },
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
