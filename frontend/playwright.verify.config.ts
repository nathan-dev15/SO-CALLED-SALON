// Alternate playwright config using non-default ports (3002/3003/8101) so this
// config can be run even when the default ports are occupied by another dev session.
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {defineConfig, devices} from '@playwright/test';

const WEB_URL = 'http://localhost:3002';
const ADMIN_URL = 'http://localhost:3003';
const MOCK_URL = 'http://localhost:8101';

const ADMIN_ENTRY = '0123456789abcdef'.repeat(4);

/** The endpoint variables each app documents, so there is no second list to keep up to date. */
const endpoints = (app: string) =>
  Object.fromEntries(
    readFileSync(join(__dirname, 'apps', app, '.env.example'), 'utf8')
      .split(/\r?\n/)
      .filter((line) => line.includes('=') && !line.startsWith('#'))
      .map((line) => [line.slice(0, line.indexOf('=')), line.slice(line.indexOf('=') + 1)]),
  );

const app = (name: 'web' | 'admin', url: string, port: number, env: Record<string, string> = {}) => ({
  command: `corepack pnpm --filter @salon/${name} exec next dev -p ${port}`,
  url,
  env: {...endpoints(name), API_BASE_URL: MOCK_URL, NEXT_TELEMETRY_DISABLED: '1', ...env},
  reuseExistingServer: false,
  timeout: 120_000,
});

export default defineConfig({
  testDir: './e2e',
  testIgnore: '**/*.booking-off.spec.ts',
  forbidOnly: !!process.env.CI,
  timeout: 90_000,
  expect: {timeout: 30_000},
  workers: 2,
  use: {
    baseURL: WEB_URL,
    trace: 'retain-on-failure',
  },
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
  webServer: [
    {command: 'node e2e/mock-backend.mjs', url: `${MOCK_URL}/__health`, reuseExistingServer: false, env: {MOCK_PORT: '8101'}},
    app('web', WEB_URL, 3002, {MARKETPLACE_DEMO: 'false', BOOKING_ENABLED: 'true'}),
    app('admin', `${ADMIN_URL}/robots.txt`, 3003, {ADMIN_ENTRY_TOKEN: ADMIN_ENTRY}),
  ],
});
