import { defineConfig, devices } from '@playwright/test'

// Browser tests: `pnpm e2e`. They build the app, start a seeded API on :8010 and the built site on :3100
// (separate from `pnpm dev` on :3000), so your dev servers and database are never touched.
// Locally, PW_CHANNEL=chrome uses your installed Google Chrome instead of downloading Chromium.
const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {}
const API_PORT = 8010
const WEB_PORT = 3100

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false, // the scenarios share one seeded database and run in order
  workers: 1,
  retries: env.CI ? 1 : 0,
  reporter: env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    channel: env.PW_CHANNEL || undefined,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chrome', use: { ...devices['Desktop Chrome'], channel: env.PW_CHANNEL || undefined } }],
  webServer: [
    {
      command: 'node e2e/start-api.mjs',
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      reuseExistingServer: false, // always start from fresh demo data
      timeout: 120_000,
      env: { E2E_API_PORT: String(API_PORT) },
    },
    {
      command: `pnpm build && vite preview --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: { ARENAHUB_API: `http://127.0.0.1:${API_PORT}` },
    },
  ],
})
