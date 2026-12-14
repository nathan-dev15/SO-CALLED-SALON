import {defineConfig, devices} from '@playwright/test';

// Run against the separately provisioned local stack. The mock suites only collect ./e2e.
export default defineConfig({
  testDir: './e2e-live',
  workers: 1,
  retries: 0,
  forbidOnly: !!process.env.CI,
  timeout: 480_000,
  expect: {timeout: 20_000},
  use: {trace: 'off', screenshot: 'off', video: 'off'},
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
});
