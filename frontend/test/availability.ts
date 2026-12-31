import {vi} from 'vitest';

export const KUMAR = '11111111-1111-4111-8111-111111111111';
export const RAVI = '22222222-2222-4222-8222-222222222222';
export const HAIRCUT = '33333333-3333-4333-8333-333333333333';
export const SHAVE = '44444444-4444-4444-8444-444444444444';
export const GROUP = '55555555-5555-4555-8555-555555555555';

export const rules = (over: Record<string, unknown> = {}) => ({
  slot_interval_minutes: 15, advance_notice_minutes: 60, accepts_bookings: true, excluded_service_ids: [], version: 'r1', ...over,
});
export const block = (date: string, over: Record<string, unknown> = {}) => ({group_id: GROUP, date, start_minute: 900, end_minute: 960, reason: 'Training', ...over});

export const range = (weekday: number, start_minute: number, end_minute: number) => ({weekday, start_minute, end_minute});
export const week = [1, 2, 3, 4, 5, 6].flatMap((weekday) => [range(weekday, 540, 780), range(weekday, 840, 1200)]);

const stylist = (id: string, name: string, over: Record<string, unknown> = {}) => ({
  id, name, specialty: 'Barber', branch_ids: ['b1'], own_hours: false, version: 'v1', hours: week, leave: [], date_hours: [], blocks: [], rules: rules(), ...over,
});

const choice = (weeks: number | null, open_until: string) => ({weeks, open_until, next_opening: '2027-01-04'});
/** The booking window as the server works it out for Wednesday 30 December 2026. */
export const advanceBooking = (weeks: number | null = null) => {
  const choices = [choice(1, '2027-01-03'), choice(2, '2027-01-10'), choice(3, '2027-01-17'), choice(4, '2027-01-24'), choice(null, '2027-02-28')];
  return {...choices.find((c) => c.weeks === weeks)!, choices};
};

/** 30 December 2026 is a Wednesday; the screen opens on Thursday 31. */
export const availability = (over: Record<string, unknown> = {}, kumar: Record<string, unknown> = {}) => ({
  today: '2026-12-30', now_minute: 600, salon_name: 'The Groom Room',
  branches: [{id: 'b1', name: 'Velachery'}],
  services: [{id: HAIRCUT, name: 'Haircut', duration_minutes: 30}, {id: SHAVE, name: 'Shave', duration_minutes: 15}],
  stylists_can_edit: true,
  advance_booking: advanceBooking(),
  salon_hours: week,
  closures: [{date: '2027-01-01', name: 'New Year'}],
  stylists: [stylist(KUMAR, 'Kumar', kumar), stylist(RAVI, 'Ravi')],
  bookings: [{id: 'bk1', stylist_id: KUMAR, customer_name: 'Meena', starts_at: '2026-12-31T10:30:00+05:30', ends_at: '2026-12-31T11:00:00+05:30', status: 'confirmed'}],
  ...over,
});

export const conflict = {id: 'bk1', customer_name: 'Meena', starts_at: '2026-12-31T10:30:00+05:30', ends_at: '2026-12-31T11:00:00+05:30'};

type Answer = {body: unknown; status?: number};
type Reply = Answer | Promise<Answer>;
export type Call = {method: string; path: string; query: URLSearchParams; body: any; headers: Headers};

/** A fake of the availability routes. `replies` is keyed by `METHOD action`, such as `PUT hours` or `GET board`. */
export function fakeApi(replies: Record<string, (call: Call) => Reply> = {}, permissions = ['tenant_admin.working-hours.read', 'tenant_admin.working-hours.write']) {
  vi.stubEnv('API_BASE_URL', 'http://backend.test');
  for (const endpoint of ['SESSION_ENDPOINT', 'TENANT_ADMIN_AVAILABILITY_PATH', 'TENANT_ADMIN_SUBSCRIPTIONS_PATH']) vi.stubEnv(endpoint, `/${endpoint}`);
  const calls: Call[] = [];
  const all: Record<string, (call: Call) => Reply> = {
    'GET board': () => ({body: availability()}),
    'PUT hours': () => ({body: {version: 'v2', changed: true, rules_version: 'r2'}}),
    'POST leave': () => ({body: {added: 1}}),
    'DELETE leave': () => ({body: {removed: 1}}),
    'PUT date-hours': () => ({body: {version: 'v2', changed: true, rules_version: 'r2'}}),
    'POST blocks': () => ({body: {added: 1, group_id: GROUP}}),
    'DELETE blocks': () => ({body: {removed: 1}}),
    'PUT rules': () => ({body: {version: 'r2', changed: true}}),
    'PUT settings': () => ({body: {changed: true}}),
    'POST check': () => ({body: {conflicts: []}}),
    'POST preview': () => ({body: {slots: [{start_minute: 540, reason: null}, {start_minute: 630, reason: 'booked'}], closed_reason: null}}),
    ...replies,
  };
  const fetchMock = vi.fn(async (input: URL, init: RequestInit = {}) => {
    const url = new URL(input);
    if (url.pathname === '/SESSION_ENDPOINT') return Response.json({role: 'TENANT_ADMIN', permissions, display_name: 'Asha'});
    if (url.pathname === '/TENANT_ADMIN_SUBSCRIPTIONS_PATH') return Response.json({rows: [{id: 's', values: {subscription_status: 'active'}}]});
    const parts = url.pathname.split('/');
    const action = parts[3] ?? parts[2] ?? 'board';
    const call: Call = {method: init.method ?? 'GET', path: url.pathname.replace('/TENANT_ADMIN_AVAILABILITY_PATH', ''), query: url.searchParams, body: init.body ? JSON.parse(String(init.body)) : undefined, headers: new Headers(init.headers)};
    calls.push(call);
    const reply = await all[`${call.method} ${action}`]!(call);
    return Response.json(reply.body, {status: reply.status ?? 200});
  });
  vi.stubGlobal('fetch', fetchMock);
  const of = (method: string, action: string) => calls.filter((c) => c.method === method && (c.path.split('/')[2] ?? c.path.split('/')[1] ?? 'board') === action);
  return {fetchMock, calls, of};
}

/** A reply that waits until the test lets it go. */
export function held(body: unknown, status = 200) {
  let release!: () => void;
  const promise = new Promise<Answer>((resolve) => {
    release = () => resolve({body, status});
  });
  return {reply: () => promise, release};
}
