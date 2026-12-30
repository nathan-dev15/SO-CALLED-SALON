import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../../test/stub-backend';
import {loadBoard} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const empty = {salon_name: 'S', branches: [], stylists: [], bookings: [], leave: [], closures: [], working_hours: []};
const session = (role = 'TENANT_ADMIN') => ({body: {role, permissions: ['tenant_admin.calendar.read'], display_name: 'Asha'}});

describe('loadBoard', () => {
  it('asks for eight weeks with the owner’s token', async () => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: session(), TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: empty}});
    await expect(loadBoard('2027-02-01')).resolves.toMatchObject({ok: true, from: '2027-02-01', to: '2027-03-28'});
    const [input, init] = fetchMock.mock.calls.at(-1) as unknown as [URL, RequestInit];
    expect(String(input)).toContain('from=2027-02-01&to=2027-03-28');
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer test-token');
  });

  it.each([['2027-02-30'], ['../x'], [undefined], [20270201]])('refuses %s without a read', async (from) => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: session(), TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: empty}});
    await expect(loadBoard(from)).resolves.toMatchObject({ok: false});
    expect(fetchMock.mock.calls.filter(([input]) => String(input).includes('CALENDAR_BOARD'))).toHaveLength(0);
  });

  it('is for owners only', async () => {
    stubBackend({SESSION_ENDPOINT: session('STYLIST'), TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: empty}});
    await expect(loadBoard('2027-02-01')).rejects.toThrow('NOT_FOUND');
  });

  it.each([[401, /sign-in/], [403, /permission/], [500, /could not be loaded/]])('words a %i refusal', async (status, message) => {
    stubBackend({SESSION_ENDPOINT: session(), TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: {}, status}});
    await expect(loadBoard('2027-02-01')).resolves.toMatchObject({ok: false, message: expect.stringMatching(message)});
  });
});
