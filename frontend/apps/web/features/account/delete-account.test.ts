import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {deleteOwnAccount, type DeleteState} from './delete-account';

const jar = vi.hoisted(() => ({get: vi.fn(), delete: vi.fn()}));
const redirect = vi.hoisted(() =>
  vi.fn((to: string) => {
    throw new Error(`REDIRECT ${to}`);
  }),
);
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect}));

const idle: DeleteState = {status: 'idle', message: ''};
const confirmed = () => {
  const form = new FormData();
  form.set('confirmation', 'DELETE');
  return form;
};
// Response.json cannot carry a 204, so the delete answers are built here.
const deletes = (status: number, role: string) => {
  const stub = stubBackend({SESSION_ENDPOINT: {body: {role, permissions: []}}});
  const fetchMock = vi.fn(async (input: string | URL | Request, init?: RequestInit) =>
    init?.method === 'DELETE' ? new Response(status === 204 ? null : '{}', {status}) : stub(input as URL));
  vi.stubGlobal('fetch', fetchMock);
  for (const name of ['ACCOUNT_DELETE_PATH', 'PARTNER_ACCOUNT_DELETE_PATH', 'STYLIST_ACCOUNT_DELETE_PATH']) vi.stubEnv(name, `/${name}`);
  return fetchMock;
};
const deleteCall = (fetchMock: ReturnType<typeof deletes>) => {
  const call = fetchMock.mock.calls.map(([url, init]) => [url as URL, init as RequestInit] as const).find(([, init]) => init.method === 'DELETE');
  return call && {path: call[0].pathname, body: JSON.parse(String(call[1].body)), auth: new Headers(call[1].headers).get('Authorization')};
};

describe('closing one account', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  it.each([
    ['CUSTOMER', '/ACCOUNT_DELETE_PATH'],
    ['TENANT_ADMIN', '/PARTNER_ACCOUNT_DELETE_PATH'],
    ['STYLIST', '/STYLIST_ACCOUNT_DELETE_PATH'],
  ])('sends {"confirm": true} to the %s endpoint, clears the cookie and leaves', async (role, path) => {
    const fetchMock = deletes(204, role);
    await expect(deleteOwnAccount(idle, confirmed())).rejects.toThrow('REDIRECT /?account=closed');
    expect(deleteCall(fetchMock)).toEqual({path, body: {confirm: true}, auth: 'Bearer test-token'});
    expect(jar.delete).toHaveBeenCalledWith('salon_session');
  });

  it.each(['', 'delete', 'DELETE ', 'yes'])('does not call the backend when %j was typed', async (typed) => {
    const fetchMock = deletes(204, 'CUSTOMER');
    const form = new FormData();
    form.set('confirmation', typed);
    expect((await deleteOwnAccount(idle, form)).status).toBe('error');
    expect(deleteCall(fetchMock)).toBeUndefined();
  });

  it('does nothing without a session', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = deletes(204, 'CUSTOMER');
    expect((await deleteOwnAccount(idle, confirmed())).message).toMatch(/session has ended/);
    expect(deleteCall(fetchMock)).toBeUndefined();
  });

  it('does not offer a Super Admin the route', async () => {
    const fetchMock = deletes(204, 'SUPER_ADMIN');
    expect((await deleteOwnAccount(idle, confirmed())).status).toBe('error');
    expect(deleteCall(fetchMock)).toBeUndefined();
  });

  it.each([
    [401, /session has ended/],
    [403, /permission/],
    [429, /Too many/],
    [500, /Nothing was changed/],
  ])('keeps the cookie and says so when the backend answers %i', async (status, message) => {
    deletes(status, 'CUSTOMER');
    const state = await deleteOwnAccount(idle, confirmed());
    expect(state.message).toMatch(message);
    expect(jar.delete).not.toHaveBeenCalled();
    expect(redirect).not.toHaveBeenCalled();
  });
});
