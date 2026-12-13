import {defineConfig, devices} from '@playwright/test';

// Minimal setup for the end-to-end tests in ./e2e (S1-09). Add `webServer` when the mock backend exists.
export default defineConfig({
  testDir: './e2e',
  forbidOnly: !!process.env.CI,
  use: {baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:3000', trace: 'retain-on-failure'},
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
});
