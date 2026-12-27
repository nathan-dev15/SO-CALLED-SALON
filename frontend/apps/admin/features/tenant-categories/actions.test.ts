import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {deleteCategory, saveCategory} from './actions';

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
  for (const [key, value] of Object.entries({name: 'Spa', position: '40', active: 'true', image_upload_id: '', ...over})) data.set(key, value);
  return data;
};
const stub = (reply: {body: unknown; status?: number} = {body: {}}, permissions = ['super_admin.tenant_categories.read', 'super_admin.tenant_categories.write']) =>
  stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}}, SUPER_ADMIN_TENANT_CATEGORIES_PATH: reply});
const sent = (mock: ReturnType<typeof stub>) => (mock.mock.calls as unknown as [URL, RequestInit][]).filter(([url]) => String(url).includes('SUPER_ADMIN_TENANT_CATEGORIES_PATH'));

beforeEach(() => jar.get.mockReturnValue({value: 'token'}));

describe('tenant category actions', () => {
  it('adds a category with a number and a yes/no', async () => {
    const mock = stub();
    expect(await saveCategory(undefined, initial, form())).toEqual({ok: true, message: 'Category added.'});
    const [, init] = sent(mock)[0]!;
    expect(init?.method).toBe('POST');
    expect(JSON.parse(String(init?.body))).toEqual({values: {name: 'Spa', position: 40, active: true, image_upload_id: ''}});
  });

  it('leaves the order to the server when it is empty', async () => {
    const mock = stub();
    await saveCategory(undefined, initial, form({position: ''}));
    expect(JSON.parse(String(sent(mock)[0]![1].body))).toEqual({values: {name: 'Spa', active: true, image_upload_id: ''}});
  });

  it('sends nothing without a name', async () => {
    const mock = stub();
    expect((await saveCategory(undefined, initial, form({name: '  '}))).ok).toBe(false);
    expect(sent(mock)).toHaveLength(0);
  });

  it('says why a name or a delete is refused', async () => {
    stub({body: {}, status: 409});
    expect((await saveCategory(ID, initial, form())).message).toBe('A category of that name already exists.');
  });

  it('deletes by id, and refuses anything else', async () => {
    const mock = stub();
    expect((await deleteCategory('nope', initial)).ok).toBe(false);
    await deleteCategory(ID, initial);
    expect(sent(mock)).toHaveLength(1);
    expect(String(sent(mock)[0]![0])).toContain(`/${ID}`);
    expect(sent(mock)[0]![1].method).toBe('DELETE');
  });

  it('is not there without the write permission', async () => {
    stub({body: {}}, ['super_admin.tenant_categories.read']);
    await expect(deleteCategory(ID, initial)).rejects.toThrow('NOT_FOUND');
  });
});
