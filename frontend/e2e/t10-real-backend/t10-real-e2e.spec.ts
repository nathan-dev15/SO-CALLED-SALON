// T10 (sprint-04): the real end-to-end flow -- register, verify email, sign in, browse
// availability, hold, confirm, reschedule, cancel -- against a REAL backend and a REAL
// PostgreSQL database. No mocked backend, no mocked clock, unlike the rest of ./e2e, which
// talks to e2e/mock-backend.mjs. Run with:
//
//   corepack pnpm exec playwright test -c playwright.t10-real-backend.config.ts
//
// Needs: the combined T10 backend branches running as real `uvicorn` (see
// playwright.t10-real-backend.config.ts's header), migrated to head, and PGHOST/PGPORT/
// PGUSER/PGPASSWORD/PGDATABASE pointed at that same database. The web app itself must be a
// production build (`next build` then this config's `next start`), not `next dev` -- see
// playwright.t10-real-backend.config.ts's header for why.
//
// One step is NOT exercised as a real user would see it: the actual delivery of the
// verification email. `app/jobs/email_worker.py`'s LINK_LIFETIMES table (and its template
// renderer) was never extended for EmailKind.EMAIL_VERIFICATION when T2 added customer
// registration -- the real worker claims the outbox row and returns
// `result=failed reason=unsupported_kind` for every one of them, so no real verification
// token is ever hashed or sent. That is a genuine, pre-existing bug on `development`
// (confirmed live against this run's own backend; see the T10 handoff report), not a
// mocking shortcut chosen for convenience. Until it is fixed, this test does for the
// customer what the (broken) worker should have done -- writes the same token hash the
// worker would have written -- and then drives the REAL `/verify-email` page and the REAL
// `POST /api/v1/auth/email/verify` endpoint with it, exactly as a clicked email link would.
// Every other step in this file is the real UI against the real API.
//
// Reschedule IS included here and genuinely passes: `features/booking/wizard.tsx` only
// preselects a stylist on reschedule from `current?.stylist_id`, but the backend's customer
// appointment list (`AppointmentResponse` in app/modules/booking/schemas.py) never includes
// a `stylist_id` field at all (only a display `stylist_name`) -- so in practice, through the
// real UI, a reschedule hold never carries a stylist_id forward, and the request_hash()
// length bug documented in t10-request-hash-length-bug.spec.ts (confirmed real at the API
// level) is not currently reachable this way. It IS still reachable from a first-time
// booking of 2+ services with an explicitly chosen stylist -- see that file.
import {execFileSync} from 'node:child_process';
import {createHash, randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {expect, test} from '@playwright/test';

const seed = JSON.parse(readFileSync(join(__dirname, 'seed-output.json'), 'utf8')) as {
  branch: string;
  service: string;
  stylist: string;
};

function psql(sql: string): string {
  return execFileSync(
    'psql',
    ['-h', process.env.PGHOST!, '-p', process.env.PGPORT!, '-U', process.env.PGUSER!,
     '-d', process.env.PGDATABASE!, '-v', 'ON_ERROR_STOP=1', '-At', '-c', sql],
    {env: process.env, encoding: 'utf8'},
  ).trim();
}

/** Next Monday, as the booking date input and the seeded salon's Monday-only hours expect. */
function nextMonday(): string {
  const d = new Date();
  do {
    d.setDate(d.getDate() + 1);
  } while (d.getUTCDay() !== 1);
  return d.toISOString().slice(0, 10);
}

test('register, verify, sign in, hold, confirm, reschedule and cancel -- real backend', async ({page}) => {
  const email = `t10.${randomUUID()}@example.test`;
  const password = 'Correct-Horse-Battery-9!';
  const date = nextMonday();

  // 1. Register (real UI, real POST /api/v1/customer/register).
  await page.goto('/register');
  await page.getByLabel('Name').fill('T10 E2E Customer');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Phone').fill('9123456780');
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', {name: 'Register'}).click();
  await expect(page.getByRole('status')).toHaveText(/Registration accepted/);

  // 2. "Deliver" the verification email -- see the file header: the real worker cannot
  // currently do this (EmailKind.EMAIL_VERIFICATION is unsupported), so this step writes
  // the same token hash the worker would have written, then drives the real verify page
  // and the real verify endpoint with it, same as a clicked email link would.
  const rawToken = `t10-verify-${randomUUID()}`;
  const tokenHashHex = createHash('sha256').update(rawToken).digest('hex');
  const userId = psql(`SELECT id FROM identity.users WHERE email = '${email}'`);
  expect(userId).toMatch(/^[0-9a-f-]{36}$/);
  const updated = psql(
    `UPDATE identity.one_time_tokens SET token_hash = decode('${tokenHashHex}', 'hex'),
       expires_at = now() + interval '1 hour'
     WHERE user_id = '${userId}' AND kind = 'email_verification' AND used_at IS NULL
     RETURNING id`,
  );
  expect(updated).not.toBe('');

  // 3. Verify (real UI, real POST /api/v1/auth/email/verify).
  await page.goto(`/verify-email#token=${rawToken}`);
  await page.getByRole('button', {name: 'Verify email'}).click();
  await expect(page.getByRole('status')).toHaveText(/verified/);

  // 4. Sign in (real UI, real POST /api/v1/auth/login).
  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', {name: 'Sign in'}).click();
  await expect(page).toHaveURL('/account');

  // 5. Browse availability, hold and confirm (real UI, real /api/v1/booking/*).
  await page.goto(`/book/${seed.branch}`);
  await page.getByLabel(/Haircut/).check();
  await page.getByLabel('Date').fill(date);
  await page.getByRole('button', {name: 'Find available slots'}).click();
  await expect(page.getByRole('radio').first()).toBeVisible();
  await page.getByRole('radio').first().check();
  await page.getByRole('button', {name: 'Reserve temporarily'}).click();

  await expect(page.getByRole('heading', {name: '3. Review reservation'})).toBeVisible();
  await expect(page.getByText('Server-quoted total: ₹300')).toBeVisible();
  await page.getByRole('button', {name: 'Confirm appointment'}).click();
  await expect(page.getByRole('heading', {name: /^Appointment confirmed$/})).toBeVisible();

  // 6. Reschedule to a different, later slot (real UI, real reschedule-confirm fix).
  await page.goto('/account/appointments');
  const row = page.locator('article', {hasText: 'Haircut'}).first();
  await expect(row).toBeVisible();
  const reference = (await row.locator('text=Reference:').innerText()).replace('Reference:', '').trim();
  await row.getByRole('link', {name: 'Reschedule'}).click();

  await expect(page.getByRole('heading', {name: 'Rescheduling'})).toBeVisible();
  await page.getByLabel('Date').fill(date);
  await page.getByRole('button', {name: 'Find available slots'}).click();
  await expect(page.getByRole('radio').last()).toBeVisible();
  await page.getByRole('radio').last().check();
  await page.getByRole('button', {name: 'Reserve temporarily'}).click();
  await expect(page.getByText('New total: ₹300')).toBeVisible();
  await page.getByRole('button', {name: 'Confirm appointment'}).click();
  await expect(page.getByRole('heading', {name: /^Appointment confirmed$/})).toBeVisible();

  // The rescheduled appointment keeps its id -- same reference as before the move. (The
  // availability-scope fix's exact blast radius -- that the OLD slot frees up and the NEW
  // one blocks, per stylist -- is checked directly against the real backend API in
  // t10-availability-after-reschedule.spec.ts, alongside this UI-level check that the
  // customer sees one appointment, not two, after the move.)
  await page.goto('/account/appointments');
  const movedRow = page.locator('article', {hasText: reference});
  await expect(movedRow).toBeVisible();
  await expect(page.locator('article', {hasText: 'Haircut'})).toHaveCount(1);

  // 7. Cancel (real UI, real POST /api/v1/booking/cancel).
  page.once('dialog', (dialog) => dialog.accept());
  await movedRow.getByRole('button', {name: 'Cancel'}).click();
  await expect(movedRow.getByRole('link', {name: 'Reschedule'})).toHaveCount(0);
});
