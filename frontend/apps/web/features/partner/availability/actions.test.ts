import {beforeEach, describe, expect, it, vi} from 'vitest';
import {fakeApi, HAIRCUT, KUMAR} from '../../../../../test/availability';
import {addLeave, checkChange, loadAvailability, previewSlots, removeLeave, saveHours} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const hours = [{weekday: 1, start: 540, end: 780}];
const writes = [
  ['saveHours', () => saveHours(KUMAR, 'v1', hours)],
  ['addLeave', () => addLeave(KUMAR, '2027-01-04', '2027-01-05', 'Trip')],
  ['removeLeave', () => removeLeave(KUMAR, '2027-01-04', '2027-01-05')],
] as const;

describe('who may change availability', () => {
  it.each(writes)('%s needs the write permission', async (_name, run) => {
    const api = fakeApi({}, ['tenant_admin.working-hours.read']);
    await expect(run()).rejects.toThrow('NOT_FOUND');
    expect(api.calls).toHaveLength(0);
  });

  it.each(writes)('%s answers an expired sign-in without throwing, so the form stays', async (_name, run) => {
    const api = fakeApi();
    jar.get.mockReturnValue(undefined);
    await expect(run()).resolves.toMatchObject({ok: false, signIn: true, message: expect.stringMatching(/still here/)});
    expect(api.calls).toHaveLength(0);
  });
});

describe('the requests', () => {
  it('reads 62 days with the owner’s token', async () => {
    const api = fakeApi();
    await expect(loadAvailability('2026-11-30')).resolves.toMatchObject({ok: true, from: '2026-11-30', to: '2027-01-30'});
    expect(api.calls[0]!.query.toString()).toBe('from=2026-11-30&to=2027-01-30');
    expect(api.calls[0]!.headers.get('authorization')).toBe('Bearer test-token');
  });

  it('sends hours in the wire shape, and null for salon hours', async () => {
    const api = fakeApi();
    await expect(saveHours(KUMAR, 'v1', hours)).resolves.toEqual({ok: true, version: 'v2', changed: true});
    await saveHours(KUMAR, 'v1', null);
    expect(api.calls.map((c) => [c.method, c.path, c.body])).toEqual([
      ['PUT', `/${KUMAR}/hours`, {version: 'v1', hours: [{weekday: 1, start_minute: 540, end_minute: 780}]}],
      ['PUT', `/${KUMAR}/hours`, {version: 'v1', hours: null}],
    ]);
  });

  it('adds, removes, checks and previews', async () => {
    const api = fakeApi({'DELETE leave': () => ({body: {removed: 2}})});
    await expect(addLeave(KUMAR, '2027-01-04', '2027-01-05', ' Trip ')).resolves.toEqual({ok: true, count: 1});
    await expect(removeLeave(KUMAR, '2027-01-04', '2027-01-05')).resolves.toEqual({ok: true, count: 2});
    await checkChange(KUMAR, {leave: {from: '2027-01-04', to: '2027-01-05'}});
    await expect(previewSlots(KUMAR, '2027-01-04', HAIRCUT)).resolves.toMatchObject({ok: true, closedReason: null, slots: [{start: 540, reason: null}, {start: 630, reason: 'booked'}]});
    expect(api.calls[0]!.body).toEqual({from: '2027-01-04', to: '2027-01-05', reason: 'Trip'});
    expect(api.calls[1]!.query.toString()).toBe('from=2027-01-04&to=2027-01-05');
    expect(api.calls[2]!.body).toEqual({leave: {from: '2027-01-04', to: '2027-01-05'}});
    expect(api.calls[3]!.body).toEqual({date: '2027-01-04', service_id: HAIRCUT});
  });

  it.each([
    ['a stylist id that is a path', () => saveHours('../x', 'v1', hours)],
    ['a range that ends first', () => saveHours(KUMAR, 'v1', [{weekday: 1, start: 800, end: 700}])],
    ['29 ranges', () => saveHours(KUMAR, 'v1', Array.from({length: 29}, () => hours[0]!))],
    ['leave that ends first', () => addLeave(KUMAR, '2027-01-05', '2027-01-04', '')],
    ['leave of 63 days', () => addLeave(KUMAR, '2027-01-01', '2027-03-04', '')],
    ['a long reason', () => addLeave(KUMAR, '2027-01-01', '2027-01-01', 'x'.repeat(81))],
  ])('refuses %s without a request', async (_what, run) => {
    const api = fakeApi();
    await expect(run()).resolves.toMatchObject({ok: false});
    expect(api.calls).toHaveLength(0);
  });

  it.each([[401, /sign/i], [403, /permission/], [404, /could not be found/], [409, /changed/], [422, /did not accept/], [429, /Too many requests/], [500, /unavailable/]])('words a %i refusal', async (status, message) => {
    fakeApi({'PUT hours': () => ({body: {error: {code: 'x', message: 'raw backend text'}}, status})});
    await expect(saveHours(KUMAR, 'v1', hours)).resolves.toMatchObject({ok: false, status, message: expect.stringMatching(message)});
  });
});
