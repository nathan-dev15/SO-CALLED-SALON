import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {deleteEntry, saveEntry} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const initial = {ok: false, message: ''};
const ID = '11111111-1111-4111-8111-111111111111';
const form = (over: Record<string, string> = {}) => {
  const data = new FormData();
  for (const [key, value] of Object.entries({portal: 'salon', label: 'Reports', route: '/partner/reports', position: '7', active: 'true', ...over})) data.set(key, value);
  return data;
};
const stub = (reply: {body: unknown; status?: number} = {body: {}}, permissions = ['super_admin.menus.read', 'super_admin.menus.write']) =>
  stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}}, SUPER_ADMIN_MENUS_PATH: reply});
const sent = (mock: ReturnType<typeof stub>) => (mock.mock.calls as unknown as [URL, RequestInit][]).filter(([url]) => String(url).includes('SUPER_ADMIN_MENUS_PATH'));

beforeEach(() => jar.get.mockReturnValue({value: 'token'}));

describe('menu entry actions', () => {
  it('adds an entry with a number and a yes/no, not their text', async () => {
    const mock = stub();
    expect(await saveEntry(undefined, initial, form())).toEqual({ok: true, message: 'Entry added.'});
    const [, init] = sent(mock)[0]!;
    expect(init?.method).toBe('POST');
    expect(JSON.parse(String(init?.body))).toEqual({values: {portal: 'salon', label: 'Reports', route: '/partner/reports', position: 7, active: true}});
  });

  it('sends nothing for a route that is not one of ours', async () => {
    const mock = stub();
    expect((await saveEntry(undefined, initial, form({route: 'https://example.com'}))).ok).toBe(false);
    expect(sent(mock)).toHaveLength(0);
  });

  it('names a route that is already used', async () => {
    stub({body: {}, status: 409});
    expect((await saveEntry(ID, initial, form())).message).toBe('This portal already has an entry for that route.');
  });

  it('deletes by id, and refuses anything else', async () => {
    const mock = stub();
    expect((await deleteEntry('nope', initial)).ok).toBe(false);
    // The stub knows no address under the list, so the one real request reads as "not found".
    expect((await deleteEntry(ID, initial)).message).toBe('This entry was not found. Reload the page.');
    expect(sent(mock)).toHaveLength(1);
    expect(String(sent(mock)[0]![0])).toContain(`/${ID}`);
    expect(sent(mock)[0]![1].method).toBe('DELETE');
  });

  it('is not there without the write permission', async () => {
    stub({body: {}}, ['super_admin.menus.read']);
    await expect(deleteEntry(ID, initial)).rejects.toThrow('NOT_FOUND');
  });
});
