import {defineConfig, devices} from '@playwright/test';

// Live QA against the real API and a throw-away PostgreSQL (scripts/qa-real-stack/stack.py starts them).
// One worker only: the tests share one set of accounts and the machine is short of memory.
// Run from frontend/:  corepack pnpm exec playwright test -c playwright.real-stack.config.ts --project=desktop
export default defineConfig({
  testDir: './e2e-real',
  workers: 1,
  retries: 0,
  fullyParallel: false,
  forbidOnly: true,
  timeout: 300_000,
  expect: {timeout: 20_000},
  outputDir: 'test-results/real-stack',
  reporter: [['list']],
  use: {trace: 'off', screenshot: 'only-on-failure', video: 'off', actionTimeout: 20_000, navigationTimeout: 60_000},
  projects: [
    {name: 'desktop', use: {...devices['Desktop Chrome'], viewport: {width: 1280, height: 800}}},
    {
      name: 'phone',
      use: {
        ...devices['Desktop Chrome'],
        viewport: {width: 390, height: 844},
        isMobile: true,
        hasTouch: true,
        deviceScaleFactor: 2,
        userAgent:
          'Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36',
      },
    },
  ],
});
