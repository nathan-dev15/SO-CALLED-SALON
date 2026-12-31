import {beforeEach, describe, expect, it, vi} from 'vitest';
import {GET} from './route';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: vi.fn()}));

const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const owner = {role: 'TENANT_ADMIN', permissions: ['tenant_admin.services.read', 'tenant_admin.services.write']};

function backendWith({session = owner, template}: {session?: object; template?: () => Response} = {}) {
  vi.stubEnv('API_BASE_URL', 'http://backend.test');
  vi.stubEnv('SESSION_ENDPOINT', '/session');
  vi.stubEnv('TENANT_ADMIN_SERVICES_PATH', '/services');
  const mock = vi.fn(async (input: string | URL | Request, _init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    if (url.pathname === '/session') return Response.json(session);
    if (url.pathname === '/services/template') return template?.() ?? new Response('PK\x03\x04', {headers: {'Content-Type': XLSX}});
    return new Response(null, {status: 404});
  });
  vi.stubGlobal('fetch', mock);
  return mock;
}

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('the services Excel template download', () => {
  it('streams the sheet as an attachment that others cannot cache', async () => {
    backendWith();
    const response = await GET();
    expect(response.status).toBe(200);
    expect(response.headers.get('content-type')).toBe(XLSX);
    expect(response.headers.get('content-disposition')).toContain('attachment');
    expect(response.headers.get('cache-control')).toBe('private, no-store');
    expect(await response.text()).toContain('PK');
  });

  it('forwards the owner\'s bearer token to the backend', async () => {
    const mock = backendWith();
    await GET();
    const [, init] = mock.mock.calls.find(([url]) => new URL(String(url)).pathname === '/services/template')!;
    expect(new Headers((init as RequestInit).headers).get('authorization')).toBe('Bearer test-token');
  });

  it('answers 401 to a visitor without calling the backend', async () => {
    jar.get.mockReturnValue(undefined);
    const mock = backendWith();
    expect((await GET()).status).toBe(401);
    expect(mock).not.toHaveBeenCalled();
  });

  it.each([
    ['a customer', {role: 'CUSTOMER', permissions: owner.permissions}],
    ['a stylist', {role: 'STYLIST', permissions: owner.permissions}],
    ['an owner who may only read', {role: 'TENANT_ADMIN', permissions: ['tenant_admin.services.read']}],
    ['an owner who must change the password', {...owner, must_change_password: true}],
  ])('answers 403 to %s without fetching the template', async (_who, session) => {
    const mock = backendWith({session});
    expect((await GET()).status).toBe(403);
    expect(mock.mock.calls.map(([url]) => new URL(String(url)).pathname)).toEqual(['/session']);
  });

  it('answers 502 when the backend cannot produce the file', async () => {
    backendWith({template: () => new Response(null, {status: 503})});
    expect((await GET()).status).toBe(502);
  });
});
