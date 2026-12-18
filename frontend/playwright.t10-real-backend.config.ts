// T10 (sprint-04): end-to-end config against a REAL backend and REAL Postgres -- no mock
// backend, unlike playwright.config.ts / playwright.verify.config.ts. This assumes:
//
//   1. The combined T10 backend branch set is already running (real `uvicorn`) at
//      process.env.T10_API_BASE_URL (default http://127.0.0.1:8010), migrated to head
//      against a real PostgreSQL database.
//   2. That database's connection details are in PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE,
//      for e2e/t10-real-backend/seed-real-salon.mjs (run as a globalSetup below) and for the
//      spec's own verification-token bypass (see t10-real-e2e.spec.ts for why that one step
//      is not "real" -- a bug found during this task, reported separately).
//   3. process.env.T10_BFF_KEY matches the backend's BFF_KEY_WEB.
//
// Only the web app is started here; the backend is started and torn down by whoever runs this
// (see the T10 handoff notes for the exact commands used to stand it up for this run).
//
// Runs the web app as a PRODUCTION build (`next build` then `next start`), not `next dev`.
// `next dev`'s Turbopack HMR relies on a WebSocket connection to the dev server
// (ws://.../_next/hmr); in this sandbox that handshake fails (`ERR_INVALID_HTTP_RESPONSE`),
// and with it client-side hydration on the page never completes (confirmed: a hydrated
// page gets __reactFiber$/__reactProps$ markers on its DOM nodes; under `next dev` here, none
// ever appeared, even after a 90s wait -- only a bare __reactContainer$ on the root). With
// hydration stuck, every form submission falls through to its pre-hydration native-POST
// fallback, which collides with this app's own `Referrer-Policy: no-referrer` header (Origin
// is sent as "null" on that fallback path) and gets rejected by Next's own Server Actions
// CSRF check ("Invalid Server Actions request"). That is a real interaction, but only
// because hydration itself is stuck -- a `next dev`/this-sandbox artifact unrelated to any
// T10 branch, not something a real user hits. A production build sidesteps it entirely (no
// HMR socket, hydration completes immediately -- confirmed) and is arguably the more honest
// thing for an E2E run to exercise anyway.
//
// A production `next start` also forces NODE_ENV=production, and `lib/backend.ts` refuses
// (by design, correctly) to call a non-HTTPS API_BASE_URL under production. So T10_API_BASE_URL
// here must be an https:// URL -- the real backend was started with a locally-generated,
// disposable self-signed cert (`uvicorn --ssl-keyfile ... --ssl-certfile ...`) for exactly
// this, and NODE_EXTRA_CA_CERTS below points Node (so the server action's own fetch()) at that
// cert's issuing cert so it is trusted without disabling TLS verification.
import {defineConfig, devices} from '@playwright/test';

const WEB_URL = process.env.T10_WEB_URL ?? 'http://127.0.0.1:3010';
const API_BASE_URL = process.env.T10_API_BASE_URL ?? 'https://127.0.0.1:8010';
const BFF_KEY = process.env.T10_BFF_KEY ?? '';
const CA_CERT = process.env.T10_API_CA_CERT ?? '';

export default defineConfig({
  testDir: './e2e/t10-real-backend',
  globalSetup: require.resolve('./e2e/t10-real-backend/global-setup.ts'),
  forbidOnly: !!process.env.CI,
  timeout: 90_000,
  expect: {timeout: 30_000},
  workers: 1, // one real customer walks through one real appointment; no concurrency needed
  retries: 0, // a real backend/db run should not need a retry to look green
  // ignoreHTTPSErrors: the API backend's cert above is a disposable, locally-generated
  // self-signed cert for this one local run, not a real/trusted CA -- see T10_API_CA_CERT.
  use: {baseURL: WEB_URL, trace: 'retain-on-failure', ignoreHTTPSErrors: true},
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
  webServer: [
    {
      // `next build` is run separately, once, before this config is invoked (see the T10
      // handoff notes) -- not chained into this command, so repeated test runs don't rebuild.
      command: `corepack pnpm --filter @salon/web exec next start -p ${new URL(WEB_URL).port}`,
      url: WEB_URL,
      env: {
        API_BASE_URL,
        BFF_KEY,
        MARKETPLACE_DEMO: 'false',
        BOOKING_ENABLED: 'true',
        NEXT_TELEMETRY_DISABLED: '1',
        NODE_ENV: 'production',
        ...(CA_CERT ? {NODE_EXTRA_CA_CERTS: CA_CERT} : {}),
      },
      reuseExistingServer: !!process.env.T10_REUSE_WEB_SERVER,
      timeout: 120_000,
    },
  ],
});
