import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {defineConfig, devices} from '@playwright/test';
import {ADMIN_ENTRY, ADMIN_URL, MOCK_URL, WEB_URL} from './e2e/test-data';

// End-to-end tests in ./e2e. They start a mock backend and both apps, on ports 3000, 3001 and 8100.
// The apps run with `next dev`: a production server refuses a backend that is not HTTPS.

/** The endpoint variables each app documents, so there is no second list to keep up to date. */
const endpoints = (app: string) =>
  Object.fromEntries(
    readFileSync(join(__dirname, 'apps', app, '.env.example'), 'utf8')
      .split(/\r?\n/)
      .filter((line) => line.includes('=') && !line.startsWith('#'))
      .map((line) => [line.slice(0, line.indexOf('=')), line.slice(line.indexOf('=') + 1)]),
  );

const app = (name: 'web' | 'admin', url: string, env: Record<string, string> = {}) => ({
  command: `corepack pnpm --filter @salon/${name} dev`,
  url,
  env: {...endpoints(name), API_BASE_URL: MOCK_URL, NEXT_TELEMETRY_DISABLED: '1', ...env},
  reuseExistingServer: false,
  timeout: 120_000,
});

export default defineConfig({
  testDir: './e2e',
  testIgnore: '**/*.booking-off.spec.ts',
  forbidOnly: !!process.env.CI,
  // The dev server compiles each route on first use, so the first visit is slow.
  timeout: 90_000,
  expect: {timeout: 30_000},
  workers: 2,
  use: {baseURL: WEB_URL, trace: 'retain-on-failure'},
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
  webServer: [
    {command: 'node e2e/mock-backend.mjs', url: `${MOCK_URL}/__health`, reuseExistingServer: false},
    // Customer booking is off by default; the flows here need it. playwright.booking-off.config.ts covers it off.
    app('web', WEB_URL, {MARKETPLACE_DEMO: 'false', BOOKING_ENABLED: 'true', SITE_URL: WEB_URL}),
    // The admin root is a 404 by design, so readiness is checked on robots.txt.
    app('admin', `${ADMIN_URL}/robots.txt`, {ADMIN_ENTRY_TOKEN: ADMIN_ENTRY}),
  ],
});
