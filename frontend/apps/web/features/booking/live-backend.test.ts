import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {availability, createHold, confirmHold, releaseHold, cancelAppointment} from './actions';

/**
 * Drives the real server actions (no mocked `fetch`, no stubbed backend) against a real
 * FastAPI backend process talking to a real PostgreSQL database, end to end:
 * availability -> hold -> confirm -> cancel, plus release on a separate hold.
 *
 * Opt-in only: it needs a running backend and a seeded salon/customer, which this frontend
 * package cannot provision on its own (that lives in `backend/`, owned by the backend team).
 * Set `LIVE_BACKEND_FIXTURE` to a JSON object produced by the harness used for the S4 frontend
 * integration verification: `{baseUrl, bffKey, token, salonId, serviceId, date}`. Without it,
 * this file is skipped so the ordinary `pnpm test` run needs nothing extra.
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

    const appointment = await confirmHold({hold_id: hold.data.id, request_id: crypto.randomUUID()});
    expect(appointment.ok).toBe(true);
    if (!appointment.ok) return;
    expect(appointment.data.status).toBe('confirmed');
    expect(appointment.data.salon_id).toBe(f.salonId);
    expect(appointment.data.can_cancel).toBe(true);

    const cancelled = await cancelAppointment(appointment.data.id);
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
    const chosen = slots.data[1] ?? slots.data[0];

    const hold = await createHold({...selection, slot_id: chosen.id, request_id: crypto.randomUUID()});
    expect(hold.ok).toBe(true);
    if (!hold.ok) return;

    const released = await releaseHold(hold.data.id);
    expect(released).toEqual({ok: true, data: {released: true}});
  });

  it('maps a real 404 (unknown salon) to the generic error, not a thrown exception', async () => {
    const f = fixture!;
    const result = await createHold({
      salon_id: '00000000-0000-0000-0000-000000000000',
      service_ids: [f.serviceId],
      date: f.date,
      slot_id: 'does-not-matter',
      request_id: crypto.randomUUID(),
    });
    expect(result).toEqual({ok: false, error: 'Request could not be completed.'});
  });

  it('maps a real 409 (slot already held by another customer) to the documented message', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], stylist_id: f.stylistId, date: f.date};
    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    const slotId = slots.data[2]?.id ?? slots.data[0].id;

    const first = await createHold({...selection, slot_id: slotId, request_id: crypto.randomUUID()});
    expect(first.ok).toBe(true);

    activeToken = f.token2;
    const second = await createHold({...selection, slot_id: slotId, request_id: crypto.randomUUID()});
    activeToken = f.token;
    expect(second).toEqual({ok: false, error: 'Availability changed. Refresh and try again.'});
  });

  it('maps a real 422 (request_id reused with a different body) to the generic error', async () => {
    const f = fixture!;
    const selection = {salon_id: f.salonId, service_ids: [f.serviceId], date: f.date};
    const slots = await availability(selection);
    expect(slots.ok).toBe(true);
    if (!slots.ok) return;
    const requestId = crypto.randomUUID();

    const first = await createHold({...selection, slot_id: slots.data[3]?.id ?? slots.data[0].id, request_id: requestId});
    expect(first.ok).toBe(true);

    const second = await createHold({...selection, slot_id: slots.data[4]?.id ?? slots.data[1]?.id ?? slots.data[0].id, request_id: requestId});
    expect(second).toEqual({ok: false, error: 'Request could not be completed.'});
  });
});
