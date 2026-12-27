import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {deleteSlab, saveSlab, setWaiver} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => { throw new Error('NOT_FOUND'); }}));

const ID = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
const initial = {ok: false, message: ''};
const form = (values: Record<string, string> = {from_amount: '900', fee: '60'}) => {
  const data = new FormData();
  for (const [key, value] of Object.entries(values)) data.set(key, value);
  return data;
};
const backendWith = (status = 200, permissions = ['super_admin.fees.read', 'super_admin.fees.write']) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}}});
  vi.stubEnv('SUPER_ADMIN_FEES_PATH', '/fees');
  const session = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) => (new URL(String(input)).pathname.startsWith('/fees') ? new Response(null, {status}) : session(input)));
  return fetchMock;
};
const sent = (fetchMock: ReturnType<typeof backendWith>) => {
  const [url, init] = fetchMock.mock.calls[1] as unknown as [URL, RequestInit];
  return {path: url.pathname, method: init.method, body: init.body === undefined ? undefined : JSON.parse(String(init.body))};
};

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('saveSlab', () => {
  it('adds a slab', async () => {
    const fetchMock = backendWith(201);
    await expect(saveSlab(undefined, initial, form())).resolves.toEqual({ok: true, message: 'Slab added.'});
    expect(sent(fetchMock)).toEqual({path: '/fees', method: 'POST', body: {values: {from_amount: '900', fee: '60'}}});
  });

  it('edits the fee alone, as for the slab that starts at 0', async () => {
    const fetchMock = backendWith();
    await expect(saveSlab(ID, initial, form({fee: '35.50'}))).resolves.toEqual({ok: true, message: 'Slab saved.'});
    expect(sent(fetchMock)).toEqual({path: '/fees', method: 'PATCH', body: {id: ID, values: {fee: '35.50'}}});
  });

  it.each<Record<string, string>>([{from_amount: '-1', fee: '1'}, {from_amount: '1', fee: 'abc'}, {from_amount: '1', fee: '1.234'}, {fee: '1'}])(
    'refuses a new slab %j before the backend',
    async (values) => {
      const fetchMock = backendWith();
      expect((await saveSlab(undefined, initial, form(values))).ok).toBe(false);
      expect(fetchMock).toHaveBeenCalledOnce();
    },
  );

  it('refuses a malformed id', async () => {
    const fetchMock = backendWith();
    expect((await saveSlab('../x', initial, form())).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it.each([
    [409, /already starts/],
    [404, /not found/],
    [429, /Too many/],
    [500, /unavailable/],
  ])('explains a %i', async (status, message) => {
    backendWith(status);
    const result = await saveSlab(ID, initial, form());
    expect(result.ok).toBe(false);
    expect(result.message).toMatch(message);
  });
});

describe('deleteSlab', () => {
  it('deletes by id', async () => {
    const fetchMock = backendWith(204);
    await expect(deleteSlab(ID, initial)).resolves.toEqual({ok: true, message: 'Slab deleted.'});
    expect(sent(fetchMock)).toEqual({path: `/fees/${ID}`, method: 'DELETE', body: undefined});
  });

  it('refuses a malformed id', async () => {
    const fetchMock = backendWith();
    expect((await deleteSlab('waiver', initial)).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});

describe('setWaiver', () => {
  it.each([true, false])('switches the waiver to %s', async (on) => {
    const fetchMock = backendWith(204);
    expect((await setWaiver(on, initial)).ok).toBe(true);
    expect(sent(fetchMock)).toEqual({path: '/fees/waiver', method: 'PATCH', body: {values: {launch_waiver: on}}});
  });

  it('refuses anything but true or false', async () => {
    const fetchMock = backendWith();
    expect((await setWaiver('yes' as unknown as boolean, initial)).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});

describe('a read-only admin', () => {
  it.each([
    () => saveSlab(undefined, initial, form()),
    () => deleteSlab(ID, initial),
    () => setWaiver(false, initial),
  ])('cannot change anything', async (change) => {
    backendWith(200, ['super_admin.fees.read']);
    await expect(change()).rejects.toThrow('NOT_FOUND');
  });
});
