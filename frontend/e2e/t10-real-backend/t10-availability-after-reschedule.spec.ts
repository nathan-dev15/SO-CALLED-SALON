// T10 (sprint-04): a direct API check (no browser needed) of the exact blast radius the
// availability-scope bug (fix/S4-availability-missing-tenant-scope) had: that a reschedule
// or cancel really frees the OLD slot and really blocks the NEW one, per stylist, against a
// REAL backend and REAL PostgreSQL -- not a mock, and not just asserted at the UI layer (see
// t10-real-e2e.spec.ts for the UI-level walk of the same scenario).
//
// Same prerequisites as t10-real-e2e.spec.ts (see playwright.t10-real-backend.config.ts).
// The one bypass -- hashing the verification token ourselves because the real email worker
// cannot currently deliver one -- is the same reported bug, not a shortcut chosen here.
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
const API = process.env.T10_API_BASE_URL ?? 'http://127.0.0.1:8010';
const BFF_KEY = process.env.T10_BFF_KEY ?? '';

function psql(sql: string): string {
  return execFileSync(
    'psql',
    ['-h', process.env.PGHOST!, '-p', process.env.PGPORT!, '-U', process.env.PGUSER!,
     '-d', process.env.PGDATABASE!, '-v', 'ON_ERROR_STOP=1', '-At', '-c', sql],
    {env: process.env, encoding: 'utf8'},
  ).trim();
}

function nextMonday(): string {
  const d = new Date();
  do {
    d.setDate(d.getDate() + 1);
  } while (d.getUTCDay() !== 1);
  return d.toISOString().slice(0, 10);
}

test('reschedule frees the old slot and blocks the new one; cancel frees it again', async ({request}) => {
  const email = `t10.avail.${randomUUID()}@example.test`;
  const password = 'Correct-Horse-Battery-9!';
  const date = nextMonday();

  const register = await request.post(`${API}/api/v1/customer/register`, {
    headers: {'X-BFF-Key': BFF_KEY},
    data: {name: 'T10 Availability Check', email, phone: '9123456781', password},
  });
  expect(register.status()).toBe(202);

  // See file header: the real worker cannot currently send an email_verification email
  // (reported bug); this writes the same hash it would have written, then drives the real
  // verify endpoint with it.
  const rawToken = `t10-avail-verify-${randomUUID()}`;
  const tokenHashHex = createHash('sha256').update(rawToken).digest('hex');
  const userId = psql(`SELECT id FROM identity.users WHERE email = '${email}'`);
  psql(
    `UPDATE identity.one_time_tokens SET token_hash = decode('${tokenHashHex}', 'hex'),
       expires_at = now() + interval '1 hour'
     WHERE user_id = '${userId}' AND kind = 'email_verification' AND used_at IS NULL`,
  );
  const verify = await request.post(`${API}/api/v1/auth/email/verify`, {
    headers: {'X-BFF-Key': BFF_KEY},
    data: {token: rawToken},
  });
  expect(verify.status()).toBe(204);

  const login = await request.post(`${API}/api/v1/auth/login`, {
    headers: {'X-BFF-Key': BFF_KEY},
    data: {email, password, role: 'CUSTOMER'},
  });
  expect(login.status()).toBe(200);
  const {access_token: token} = await login.json();
  const auth = {'X-BFF-Key': BFF_KEY, Authorization: `Bearer ${token}`};

  const availability = (slotDate: string, stylistId?: string) =>
    request.post(`${API}/api/v1/booking/availability`, {
      headers: auth,
      data: {salon_id: seed.branch, service_ids: [seed.service], date: slotDate, stylist_id: stylistId},
    });

  const firstPass = await availability(date);
  expect(firstPass.status()).toBe(200);
  const slots: Array<{id: string; start: string}> = await firstPass.json();
  // Reschedule is refused within 2 hours of the appointment's start (D-018/G6); keep clear
  // of that cutoff so this test exercises the fix, not that unrelated rule.
  const safe = slots.filter((s) => Date.parse(s.start) - Date.now() > 4 * 60 * 60 * 1000);
  expect(safe.length).toBeGreaterThan(1);
  const originalSlot = safe[0].id;
  const newSlot = safe[safe.length - 1].id;
  expect(originalSlot).not.toBe(newSlot);

  // Hold + confirm the original slot. `stylist_id` is deliberately left unset here (auto-pick
  // among the branch's stylists) -- see t10-request-hash-length-bug.spec.ts: a hold that
  // carries BOTH an explicit stylist_id and a reschedule_id (exactly what the real booking
  // wizard sends on every reschedule of a stylist-assigned appointment) trips a genuine,
  // pre-existing `holds_request_hash` length bug. Only one stylist is seeded for this salon,
  // so the per-stylist assertions below are unambiguous regardless.
  const hold1 = await request.post(`${API}/api/v1/booking/holds`, {
    headers: auth,
    data: {salon_id: seed.branch, service_ids: [seed.service], date, slot_id: originalSlot, request_id: randomUUID()},
  });
  expect(hold1.status(), await hold1.text()).toBe(200);
  const {id: holdId1} = await hold1.json();
  const confirm1 = await request.post(`${API}/api/v1/booking/confirm`, {
    headers: auth,
    data: {hold_id: holdId1, request_id: randomUUID()},
  });
  expect(confirm1.status()).toBe(200);
  const appointment = await confirm1.json();

  // Reschedule to the new slot (again, no explicit stylist_id -- see above).
  const hold2 = await request.post(`${API}/api/v1/booking/holds`, {
    headers: auth,
    data: {
      salon_id: seed.branch, service_ids: [seed.service],
      date, slot_id: newSlot, request_id: randomUUID(), reschedule_id: appointment.id,
    },
  });
  expect(hold2.status(), await hold2.text()).toBe(200);
  const {id: holdId2} = await hold2.json();
  const confirm2 = await request.post(`${API}/api/v1/booking/confirm`, {
    headers: auth,
    data: {hold_id: holdId2, request_id: randomUUID()},
  });
  expect(confirm2.status()).toBe(200);
  const rescheduled = await confirm2.json();
  expect(rescheduled.id).toBe(appointment.id); // moved in place, not a second appointment

  // The exact bug this fix covers: availability(), scoped to this one stylist, must show the
  // OLD slot free again and the NEW slot busy.
  const afterReschedule = await availability(date, seed.stylist);
  const afterSlots: Array<{id: string}> = await afterReschedule.json();
  const afterIds = new Set(afterSlots.map((s) => s.id));
  expect(afterIds.has(originalSlot)).toBe(true);
  expect(afterIds.has(newSlot)).toBe(false);

  // Cancel; the new slot frees up too.
  const cancel = await request.post(`${API}/api/v1/booking/cancel`, {
    headers: auth,
    data: {appointment_id: appointment.id},
  });
  expect(cancel.status()).toBe(200);
  const afterCancel = await availability(date, seed.stylist);
  const afterCancelIds = new Set((await afterCancel.json()).map((s: {id: string}) => s.id));
  expect(afterCancelIds.has(newSlot)).toBe(true);
});
