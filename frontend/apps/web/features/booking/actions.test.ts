import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {availability, availableDates, cancelAppointment, createHold, registerCustomer, updateProfile} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));

const rejected = {ok: false, error: 'Choose a valid date, today or later.'};

const backendWith = () =>
  stubBackend({
    SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}},
    BOOKING_AVAILABILITY_PATH: {body: []},
    BOOKING_HOLD_PATH: {body: {id: 'hold-1', expires_at: '2028-02-29T10:00:00+05:30', total: 500, currency: 'INR'}},
  });

const search = (date: unknown) => availability({salon_id: 'salon-1', service_ids: ['cut'], date});
const hold = (date: unknown) =>
  createHold({salon_id: 'salon-1', service_ids: ['cut'], date, slot_id: 'slot-1', request_id: '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a'});

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
  // 01:30 on 14 December in India, while UTC is still on 13 December.
  vi.useFakeTimers({toFake: ['Date'], now: new Date('2026-12-13T20:00:00Z')});
});
afterEach(() => {
  vi.useRealTimers();
});

describe.each([
  ['availability search', search],
  ['hold', hold],
])('booking date in a %s', (_label, send) => {
  it.each([
    ['a long past date', '2000-01-01'],
    ['yesterday in India, still today in UTC', '2026-12-13'],
    ['a month that does not exist', '2027-99-99'],
    ['31 April', '2027-04-31'],
    ['29 February in a common year', '2027-02-29'],
    ['a date with a time', '2027-01-01T10:00:00Z'],
    ['an unpadded date', '2027-1-1'],
    ['a number', 20270101],
    ['nothing', undefined],
  ])('rejects %s before calling the backend', async (_name, date) => {
    const fetchMock = backendWith();
    await expect(send(date)).resolves.toEqual(rejected);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ['today in India', '2026-12-14'],
    ['a later date', '2027-01-31'],
    ['29 February in a leap year', '2028-02-29'],
  ])('accepts %s', async (_name, date) => {
    const fetchMock = backendWith();
    await expect(send(date)).resolves.toMatchObject({ok: true});
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe('the India day boundary', () => {
  it.each([
    ['one second before midnight', '2026-12-13T18:29:59Z', true],
    ['midnight', '2026-12-13T18:30:00Z', false],
  ])('at %s', async (_label, now, allowed) => {
    vi.setSystemTime(new Date(now));
    backendWith();
    await expect(search('2026-12-13')).resolves.toMatchObject({ok: allowed});
  });
});

describe('other invalid booking input', () => {
  it('keeps the general message', async () => {
    const fetchMock = backendWith();
    await expect(availability({salon_id: 'salon-1', service_ids: [], date: '2027-01-01'})).resolves.toEqual({ok: false, error: 'Invalid request.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

const customer = {name: 'Test Customer', email: 'customer@example.test', phone: '', password: 'a-test-only-password'};

describe.each([
  ['profile update', updateProfile, 'Check profile fields.'],
  ['registration', registerCustomer, 'Check fields; password must contain at least 12 characters.'],
])('a %s argument that is not a form', (_label, action, message) => {
  it.each([
    ['nothing', undefined],
    ['null', null],
    ['a string', 'name'],
    ['a plain object', customer],
    ['a list of entries', Object.entries(customer)],
  ])('rejects %s as invalid input, without a backend call', async (_name, argument) => {
    const fetchMock = backendWith();
    await expect(action('', argument as unknown as FormData)).resolves.toBe(message);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe('availability keeps reschedule_id (M2)', () => {
  it('sends it to the backend', async () => {
    const fetchMock = backendWith();
    await availability({salon_id: 'salon-1', service_ids: ['cut'], date: '2027-01-31', reschedule_id: 'appt-1'});
    const call = fetchMock.mock.calls.find(([url]) => String(url).includes('BOOKING_AVAILABILITY_PATH'))!;
    expect(JSON.parse(((call as unknown[])[1] as RequestInit).body as string)).toMatchObject({reschedule_id: 'appt-1'});
  });
});

describe('refusals from the backend (M5)', () => {
  const refuse = (status: number, code?: string) =>
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}},
      BOOKING_CANCEL_PATH: {status, body: code ? {error: {code, message: 'internal wording'}} : {}},
    });

  it.each([
    [422, 'cancel_window_closed', 'It is too late to cancel online. Please contact the salon.'],
    [422, 'not_cancellable', 'This appointment can no longer be cancelled.'],
    [429, undefined, 'Too many requests. Wait a moment and try again.'],
    [503, undefined, 'Request could not be completed.'],
  ])('status %i code %s', async (status, code, error) => {
    refuse(status, code);
    const result = await cancelAppointment('appt-1');
    expect(result).toMatchObject({ok: false, error, status});
    if (code) expect(result).toMatchObject({code});
  });
});

describe('available dates', () => {
  const answer = {dates: ['2026-12-31'], open_until: '2027-01-03', next_opening: '2027-01-04'};
  const ask = (input: unknown, body: unknown = answer) => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}}, BOOKING_AVAILABLE_DATES_PATH: {body}});
    return {fetchMock, result: availableDates(input)};
  };

  it('returns the dates of the server', async () => {
    await expect(ask({salon_id: 'salon-1', service_ids: ['cut']}).result).resolves.toEqual({ok: true, data: answer});
  });

  it.each([[{salon_id: 'salon-1', service_ids: []}], [{salon_id: 'salon-1', service_ids: ['cut', 'cut']}], [undefined]])('refuses %j before calling the backend', async (input) => {
    const {fetchMock, result} = ask(input);
    await expect(result).resolves.toEqual({ok: false, error: 'Invalid request.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses an answer that is not a list of dates', async () => {
    await expect(ask({salon_id: 'salon-1', service_ids: ['cut']}, {...answer, dates: ['tomorrow']}).result).resolves.toMatchObject({ok: false});
  });
});
