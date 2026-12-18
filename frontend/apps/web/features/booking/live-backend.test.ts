import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {availability, createHold, confirmHold, releaseHold, cancelAppointment} from './actions';
import {appointment} from './model';
import {request} from './repository';

/**
 * Drives the real server actions (no mocked `fetch`, no stubbed backend) against a real
 * FastAPI backend process talking to a real PostgreSQL database, end to end:
 * availability -> hold -> confirm -> cancel, release on a separate hold, and a reschedule
 * round trip, plus the 404/409/422 error-shape mappings in repository.ts's request().
 *
 * This is a re-verification against `development`'s actual booking contract (schemas.py on
 * feat/S4-05-reschedule, stacked on fix/S4-04-hold-confirm-release-500s): the earlier run of
 * this file (commit 1a0a726) targeted a since-superseded backend branch and is not trustworthy
 * for development's contract. Re-running it here found one real mismatch, now fixed in
 * model.ts/appointment-details.tsx/rules.ts/wizard.tsx: `AppointmentResponse.services` and
 * `HoldResponse.services` are `list[str]` (service names only) on the real backend, not
 * `{id,name,price}` objects -- the frontend's zod schemas required the object shape, so every
 * real confirm/cancel/list response with a non-empty `services` array failed `schema.parse`
 * and surfaced as a generic "Service unavailable or invalid API response." error.
 *
 * Opt-in only: it needs a running backend and a seeded salon/customers, which this frontend
 * package cannot provision on its own (that lives in `backend/`, owned by the backend team).
 * Set `LIVE_BACKEND_FIXTURE` to a JSON object produced by the harness used for this
 * verification: `{baseUrl, bffKey, token, token2, salonId, serviceId, stylistId, date}`.
 * Without it, this file is skipped so the ordinary `pnpm test` run needs nothing extra.
 *
 * Backend bug found while verifying (out of scope for this file to fix -- not owned by
 * frontend): `release()` (app/modules/booking/repository.py `release_hold`) only flips the
 * hold's status to `released`; it never deletes the matching `booking.stylist_claims` row.
 * The slot then stays blocked for that stylist forever (a later `availability()` call still
 * shows it as free, since that only excludes `active` holds, but a real hold attempt on it
 * 409s). `confirm()` and `cancel()` do not have this problem. Tests below pick slots far
 * enough apart (by at least an hour) that this leftover claim from the "releases a hold" test
 * cannot collide with any other test's slot.
 */
const raw = process.env.LIVE_BACKEND_FIXTURE;
const fixture = raw
  ? (JSON.parse(raw) as {baseUrl: string; bffKey: string; token: string; token2: string; salonId: string; serviceId: string; stylistId: string; date: string})
  : null;

// Lets a test act as the second seeded customer for a conflict check, then switch back.
let activeToken = fixture?.token;
const jar = {get: () => (activeToken ? {value: activeToken} : undefined)};
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));

describe.runIf(fixture)('booking actions against a real backend (LIVE_BACKEND_FIXTURE)', () => {
  beforeEach(() => {
    if (!fixture) return;
    vi.stubEnv('API_BASE_URL', fixture.baseUrl);
    vi.stubEnv('BFF_KEY', fixture.bffKey);
    vi.stubEnv('SESSION_ENDPOINT', '/api/v1/session');
    vi.stubEnv('BOOKING_AVAILABILITY_PATH', '/api/v1/booking/availability');
    vi.stubEnv('BOOKING_HOLD_PATH', '/api/v1/booking/holds');
    vi.stubEnv('BOOKING_CONFIRM_PATH', '/api/v1/booking/confirm');
    vi.stubEnv('BOOKING_RELEASE_PATH', '/api/v1/booking/release');
    vi.stubEnv('BOOKING_CANCEL_PATH', '/api/v1/booking/cancel');
    vi.stubEnv('BOOKING_LIST_PATH', '/api/v1/customer/appointments');
  });
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('runs the full availability -> hold -> confirm -> cancel chain', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], date: f.date};

    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    expect(slots.data.length).toBeGreaterThan(0);

    const hold = await createHold({...selection, slot_id: slots.data[0].id, request_id: crypto.randomUUID()});
    expect(hold.ok).toBe(true);
    if (!hold.ok) return;
    expect(hold.data.total).toBe(300);
    expect(hold.data.currency).toBe('INR');

    const appt = await confirmHold({hold_id: hold.data.id, request_id: crypto.randomUUID()});
    expect(appt.ok).toBe(true);
    if (!appt.ok) return;
    expect(appt.data.status).toBe('confirmed');
    expect(appt.data.salon_id).toBe(f.salonId);
    expect(appt.data.can_cancel).toBe(true);
    // Real contract: services is a list of plain names (AppointmentResponse.services: list[str]).
    expect(appt.data.services).toEqual(['Haircut']);

    const cancelled = await cancelAppointment(appt.data.id);
    expect(cancelled.ok).toBe(true);
    if (!cancelled.ok) return;
    expect(cancelled.data.status).toBe('cancelled');
    expect(cancelled.data.can_cancel).toBe(false);
  });

  it('releases a hold that was never confirmed', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], date: f.date};

    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    // A different slot than the first test used, so the two tests do not race for the same hold.
    // Well clear of the other tests' slots: `release` leaves its stylist claim behind (a real
    // backend bug, see the file comment above), so this slot stays blocked for the rest of the run.
    const chosen = slots.data[4] ?? slots.data[0];

    const hold = await createHold({...selection, slot_id: chosen.id, request_id: crypto.randomUUID()});
    expect(hold.ok).toBe(true);
    if (!hold.ok) return;

    const released = await releaseHold(hold.data.id);
    expect(released).toEqual({ok: true, data: {released: true}});
  });

  it('maps a real 404 (unknown salon) to the by-status message, not a thrown exception', async () => {
    const f = fixture!;
    const result = await createHold({
      salon_id: '00000000-0000-0000-0000-000000000000',
      service_ids: [f.serviceId],
      date: f.date,
      slot_id: 'does-not-matter',
      request_id: crypto.randomUUID(),
    });
    expect(result).toEqual({ok: false, error: 'We could not find that. It may have been removed.', code: 'not_found', status: 404});
  });

  it('maps a real 409 (slot already held by another customer) to the documented message', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], stylist_id: f.stylistId, date: f.date};
    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    const slotId = slots.data[8]?.id ?? slots.data[0].id;

    const first = await createHold({...selection, slot_id: slotId, request_id: crypto.randomUUID()});
    expect(first.ok).toBe(true);

    activeToken = f.token2;
    const second = await createHold({...selection, slot_id: slotId, request_id: crypto.randomUUID()});
    activeToken = f.token;
    expect(second).toEqual({ok: false, error: 'Availability changed. Refresh and try again.', code: 'conflict', status: 409});
  });

  it('maps a real 422 (request_id reused with a different body) to the generic error', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], date: f.date};
    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    const requestId = crypto.randomUUID();

    const first = await createHold({...selection, slot_id: slots.data[12]?.id ?? slots.data[0].id, request_id: requestId});
    expect(first.ok).toBe(true);

    const second = await createHold({...selection, slot_id: slots.data[13]?.id ?? slots.data[1]?.id ?? slots.data[0].id, request_id: requestId});
    expect(second).toEqual({ok: false, error: 'That request could not be repeated. Choose the time again.', code: 'request_id_reused', status: 422});
  });

  it('the appointments list parses real AppointmentResponse rows (services as names)', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], date: f.date};
    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    const chosen = slots.data[16] ?? slots.data[0];

    const hold = await createHold({...selection, slot_id: chosen.id, request_id: crypto.randomUUID()});
    expect(hold.ok).toBe(true);
    if (!hold.ok) return;
    const confirmed = await confirmHold({hold_id: hold.data.id, request_id: crypto.randomUUID()});
    expect(confirmed.ok).toBe(true);
    if (!confirmed.ok) return;

    const list = await request('BOOKING_LIST_PATH', appointment.array(), undefined, 'GET');
    expect(list.ok).toBe(true);
    if (!list.ok) return;
    const row = list.data.find(a => a.id === confirmed.data.id);
    expect(row).toBeDefined();
    expect(row?.services).toEqual(['Haircut']);

    await cancelAppointment(confirmed.data.id);
  });

  it('a reschedule round trip (hold with reschedule_id -> confirm) moves the appointment in place, not a second one', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], date: f.date};
    const firstSlots = await availability(selection);
    expect(firstSlots.ok).toBe(true);
    if (!firstSlots.ok) return;
    const original = firstSlots.data[2] ?? firstSlots.data[0];

    const originalHold = await createHold({...selection, slot_id: original.id, request_id: crypto.randomUUID()});
    expect(originalHold.ok).toBe(true);
    if (!originalHold.ok) return;
    const originalAppt = await confirmHold({hold_id: originalHold.data.id, request_id: crypto.randomUUID()});
    expect(originalAppt.ok).toBe(true);
    if (!originalAppt.ok) return;

    // Availability for the reschedule carries reschedule_id so the appointment's own time is
    // not shown as taken (M2); a fresh slot is chosen for the move.
    const rescheduleInput = {...selection, reschedule_id: originalAppt.data.id};
    const rescheduleSlots = await availability(rescheduleInput);
    expect(rescheduleSlots.ok).toBe(true);
    if (!rescheduleSlots.ok) return;
    const moved = rescheduleSlots.data.find(s => s.start !== original.start) ?? rescheduleSlots.data[0];

    const moveHold = await createHold({
      ...rescheduleInput,
      slot_id: moved.id,
      request_id: crypto.randomUUID(),
      reschedule_id: originalAppt.data.id,
    });
    expect(moveHold.ok).toBe(true);
    if (!moveHold.ok) return;

    const movedAppt = await confirmHold({hold_id: moveHold.data.id, request_id: crypto.randomUUID()});
    expect(movedAppt.ok).toBe(true);
    if (!movedAppt.ok) return;
    // The real contract keeps the same appointment id across a reschedule confirm (S4-05 fix).
    expect(movedAppt.data.id).toBe(originalAppt.data.id);
    expect(movedAppt.data.start).not.toBe(originalAppt.data.start);

    const list = await request('BOOKING_LIST_PATH', appointment.array(), undefined, 'GET');
    expect(list.ok).toBe(true);
    if (!list.ok) return;
    // Exactly one appointment for this booking, not two: the reschedule must not leave the
    // old row behind alongside a new one.
    const matches = list.data.filter(a => a.id === originalAppt.data.id || a.start === original.start);
    expect(matches).toHaveLength(1);
    expect(matches[0].id).toBe(originalAppt.data.id);
    expect(matches[0].start).toBe(movedAppt.data.start);

    await cancelAppointment(originalAppt.data.id);
  });
});
