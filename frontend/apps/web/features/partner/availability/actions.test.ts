import {beforeEach, describe, expect, it, vi} from 'vitest';
import {fakeApi, GROUP, HAIRCUT, KUMAR, SHAVE} from '../../../../../test/availability';
import {addBlock, addLeave, addLeaveDates, checkChange, loadAvailability, previewSlots, removeBlock, removeLeave, saveDateHours, saveHours, saveRules, saveSettings} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const hours = [{weekday: 1, start: 540, end: 780}];
const writes = [
  ['saveHours', () => saveHours(KUMAR, 'v1', hours)],
  ['addLeave', () => addLeave(KUMAR, '2027-01-04', '2027-01-05', 'Trip')],
  ['removeLeave', () => removeLeave(KUMAR, '2027-01-04', '2027-01-05')],
  ['addLeaveDates', () => addLeaveDates(KUMAR, ['2027-01-04'], '')],
  ['saveDateHours', () => saveDateHours(KUMAR, 'v1', ['2027-01-04'], null)],
  ['addBlock', () => addBlock(KUMAR, {from: '2027-01-04', to: '2027-01-04', start: 600, end: 660}, '')],
  ['removeBlock', () => removeBlock(KUMAR, GROUP)],
  ['saveRules', () => saveRules(KUMAR, 'r1', {interval: 15, notice: 60, accepts: true, excluded: []})],
  ['saveSettings', () => saveSettings({stylistsCanEdit: false})],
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
    await expect(saveHours(KUMAR, 'v1', hours)).resolves.toEqual({ok: true, version: 'v2', changed: true, rulesVersion: 'r2'});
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

describe('stage 2 and 3 requests', () => {
  const span = {from: '2027-01-04', to: '2027-01-05', start: 600, end: 660};
  const chosen = {interval: 20, notice: 0, accepts: false, excluded: [SHAVE]};

  it('sends the wire shapes', async () => {
    const api = fakeApi();
    await expect(saveDateHours(KUMAR, 'v1', ['2027-01-04'], [{start: 600, end: 660}])).resolves.toEqual({ok: true, version: 'v2', changed: true, rulesVersion: 'r2'});
    await expect(addBlock(KUMAR, span, ' Course ')).resolves.toEqual({ok: true, count: 1, groupId: GROUP});
    await expect(removeBlock(KUMAR, GROUP)).resolves.toEqual({ok: true, count: 1});
    await expect(saveRules(KUMAR, 'r1', chosen)).resolves.toEqual({ok: true, version: 'r2', changed: true});
    await expect(saveSettings({stylistsCanEdit: false})).resolves.toEqual({ok: true, changed: true});
    await checkChange(KUMAR, {block: span});
    const wire = {from: '2027-01-04', to: '2027-01-05', start_minute: 600, end_minute: 660};
    expect(api.calls.map((c) => [c.method, c.path, c.body])).toEqual([
      ['PUT', `/${KUMAR}/date-hours`, {version: 'v1', dates: ['2027-01-04'], hours: [{start_minute: 600, end_minute: 660}]}],
      ['POST', `/${KUMAR}/blocks`, {...wire, reason: 'Course'}],
      ['DELETE', `/${KUMAR}/blocks/${GROUP}`, undefined],
      ['PUT', `/${KUMAR}/rules`, {version: 'r1', slot_interval_minutes: 20, advance_notice_minutes: 0, accepts_bookings: false, excluded_service_ids: [SHAVE]}],
      ['PUT', '/settings', {stylists_can_edit: false}],
      ['POST', `/${KUMAR}/check`, {block: wire}],
    ]);
  });

  it('sends chosen dates for leave, and the interval with the hours', async () => {
    const api = fakeApi();
    const dates = ['2027-01-04', '2027-01-06'];
    await addLeaveDates(KUMAR, dates, '');
    await checkChange(KUMAR, {leave: {dates}});
    await saveHours(KUMAR, 'v1', null, 30);
    await saveDateHours(KUMAR, 'v1', dates, null, 5);
    expect(api.calls.map((c) => c.body)).toEqual([
      {dates, reason: ''},
      {leave: {dates}},
      {version: 'v1', hours: null, slot_interval_minutes: 30},
      {version: 'v1', dates, hours: null, slot_interval_minutes: 5},
    ]);
  });

  it('sends the booking window, null for 60 days', async () => {
    const api = fakeApi();
    await saveSettings({advanceWeeks: 3});
    await saveSettings({advanceWeeks: null});
    expect(api.calls.map((c) => [c.path, c.body])).toEqual([['/settings', {advance_booking_weeks: 3}], ['/settings', {advance_booking_weeks: null}]]);
  });

  const period = (start: number) => ({start, end: start + 30});
  it.each([
    ['settings with nothing in them', () => saveSettings({})],
    ['5 weeks ahead', () => saveSettings({advanceWeeks: 5})],
    ['an unknown setting', () => saveSettings({stylistsCanEdit: true, other: 1})],
    ['no leave dates', () => addLeaveDates(KUMAR, [], '')],
    ['63 leave dates', () => addLeaveDates(KUMAR, Array.from({length: 63}, (_, i) => new Date(Date.UTC(2027, 0, i + 1)).toISOString().slice(0, 10)), '')],
    ['a repeated leave date', () => checkChange(KUMAR, {leave: {dates: ['2027-01-04', '2027-01-04']}})],
    ['another interval with the hours', () => saveHours(KUMAR, 'v1', null, 25)],
    ['no dates', () => saveDateHours(KUMAR, 'v1', [], null)],
    ['32 dates', () => saveDateHours(KUMAR, 'v1', Array.from({length: 32}, (_, i) => `2027-03-${String(i + 1).padStart(2, '0')}`), null)],
    ['a repeated date', () => saveDateHours(KUMAR, 'v1', ['2027-01-04', '2027-01-04'], null)],
    ['an empty day', () => saveDateHours(KUMAR, 'v1', ['2027-01-04'], [])],
    ['5 periods', () => saveDateHours(KUMAR, 'v1', ['2027-01-04'], [0, 60, 120, 180, 240].map(period))],
    ['overlapping periods', () => saveDateHours(KUMAR, 'v1', ['2027-01-04'], [period(600), period(620)])],
    ['a block that ends first', () => addBlock(KUMAR, {...span, end: 600}, '')],
    ['a NUL in the reason', () => addBlock(KUMAR, span, 'a\0b')],
    ['another interval', () => saveRules(KUMAR, 'r1', {...chosen, interval: 25})],
    ['another notice', () => saveRules(KUMAR, 'r1', {...chosen, notice: 45})],
    ['a repeated service', () => saveRules(KUMAR, 'r1', {...chosen, excluded: [SHAVE, SHAVE]})],
    ['a group id that is a path', () => removeBlock(KUMAR, '../x')],
  ])('refuses %s without a request', async (_what, run) => {
    const api = fakeApi();
    await expect(run()).resolves.toMatchObject({ok: false});
    expect(api.calls).toHaveLength(0);
  });

  it('passes on the error code of a refusal', async () => {
    fakeApi({'PUT rules': () => ({body: {error: {code: 'stale_version'}}, status: 409})});
    await expect(saveRules(KUMAR, 'r1', chosen)).resolves.toMatchObject({ok: false, status: 409, code: 'stale_version'});
  });
});
