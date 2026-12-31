import {beforeEach, describe, expect, it, vi} from 'vitest';
import {commitImport, previewImport} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
vi.mock('react', async (original) => ({...(await original<object>()), cache: <T>(read: T) => read}));

const all = ['tenant_admin.services.read', 'tenant_admin.services.write'];
const CHECK = {total: 2, valid: 1, invalid: 1, adding: [{row: 2, name: 'Cut', price: 200, duration_minutes: 30, category: 'Hair', customer_group: 'everyone', stylists: ''}], problems: [{row: 3, messages: ['Choose a category.']}]};

function backendWith({status = 200, body = {}, permissions = all, role = 'TENANT_ADMIN'} = {}) {
  vi.stubEnv('API_BASE_URL', 'http://backend.test');
  vi.stubEnv('SESSION_ENDPOINT', '/session');
  vi.stubEnv('TENANT_ADMIN_SERVICES_PATH', '/services');
  const mock = vi.fn(async (input: string | URL | Request, _init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    if (url.pathname === '/session') return Response.json({role, permissions});
    if (url.pathname.startsWith('/services')) return Response.json(body, {status});
    return new Response(null, {status: 404});
  });
  vi.stubGlobal('fetch', mock);
  return mock;
}

const sheet = () => {
  const form = new FormData();
  form.append('file', new Blob([new Uint8Array([80, 75, 3, 4])]), 'services.xlsx');
  return form;
};
const calls = (mock: ReturnType<typeof backendWith>) =>
  mock.mock.calls.map(([url, init]) => ({path: new URL(String(url)).pathname, method: (init as RequestInit | undefined)?.method}));

describe('service import actions', () => {
  beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

  it('previews a sheet and returns the check', async () => {
    const mock = backendWith({body: CHECK});
    expect(await previewImport(sheet())).toEqual({ok: true, check: CHECK});
    expect(calls(mock)).toContainEqual({path: '/services/import/preview', method: 'POST'});
  });

  it('words a preview refusal by its code', async () => {
    backendWith({status: 422, body: {error: {code: 'import_wrong_header'}}});
    const result = await previewImport(sheet());
    expect(result).toEqual({ok: false, message: 'The columns do not match the template. Download it again.'});
  });

  it('commits a clean sheet and counts what was added', async () => {
    const mock = backendWith({status: 201, body: {added: 2}});
    expect(await commitImport(sheet())).toEqual({ok: true, message: '2 services added.'});
    expect(calls(mock)).toContainEqual({path: '/services/import', method: 'POST'});
    expect(calls(mock)).not.toContainEqual({path: '/services/import/preview', method: 'POST'});
  });

  it('words a commit that still has problems', async () => {
    backendWith({status: 422, body: {error: {code: 'import_has_problems'}}});
    const result = await commitImport(sheet());
    expect(result).toEqual({ok: false, message: 'Some rows could not be added. Fix the marked rows and upload again.'});
  });

  it('refuses an empty file before calling the backend', async () => {
    const mock = backendWith({body: CHECK});
    const form = new FormData();
    form.append('file', new Blob([]), 'services.xlsx');
    expect((await previewImport(form)).ok).toBe(false);
    expect(mock.mock.calls.filter(([url]) => new URL(String(url)).pathname.startsWith('/services'))).toEqual([]);
  });

  it('keeps the form when the sign-in has expired', async () => {
    jar.get.mockReturnValue(undefined);
    backendWith({body: CHECK});
    expect(await previewImport(sheet())).toEqual({ok: false, message: 'Your session has ended. Sign in again.'});
  });

  it('is not found without the write permission', async () => {
    backendWith({permissions: ['tenant_admin.services.read']});
    await expect(previewImport(sheet())).rejects.toThrow('NOT_FOUND');
  });
});
