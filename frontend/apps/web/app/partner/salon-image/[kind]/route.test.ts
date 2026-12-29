import {beforeEach, describe, expect, it, vi} from 'vitest';
import {LOGO_ID, salonBody} from '../../../../../../test/shop-profile';
import {GET} from './route';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: vi.fn()}));

const STORED = 'https://files.test/logo.png';
const owner = {role: 'TENANT_ADMIN', permissions: ['tenant_admin.salon.read']};
type Options = {session?: object; salon?: () => Response; link?: () => Response; image?: () => Response};

function backendWith({session = owner, salon, link, image}: Options = {}) {
  vi.stubEnv('API_BASE_URL', 'http://backend.test');
  vi.stubEnv('SESSION_ENDPOINT', '/session');
  vi.stubEnv('TENANT_ADMIN_SALON_PATH', '/salon');
  vi.stubEnv('PUBLIC_UPLOADS_PATH', '/uploads');
  const mock = vi.fn(async (input: string | URL | Request, _init?: RequestInit) => {
    const url = String(input);
    if (url === 'http://backend.test/session') return Response.json(session);
    if (url === 'http://backend.test/salon') return salon?.() ?? Response.json(salonBody({logo_upload_id: LOGO_ID}));
    if (url === `http://backend.test/uploads/${LOGO_ID}`) return link?.() ?? Response.json({url: STORED});
    if (url === STORED) return image?.() ?? new Response('picture', {headers: {'Content-Type': 'image/png'}});
    return new Response(null, {status: 404});
  });
  vi.stubGlobal('fetch', mock);
  return mock;
}
const get = (kind: string, query = '') => GET(new Request(`http://web.test/partner/salon-image/${kind}${query}`), {params: Promise.resolve({kind})});

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('the owner\'s salon image', () => {
  it('streams the stored logo and never lets it be cached by others', async () => {
    const mock = backendWith();
    const response = await get('logo');
    expect(response.status).toBe(200);
    expect(response.headers.get('content-type')).toBe('image/png');
    expect(response.headers.get('cache-control')).toBe('private, no-store');
    expect(await response.text()).toBe('picture');
    const [, init] = mock.mock.calls.find(([url]) => String(url) === STORED)!;
    expect(init).toMatchObject({redirect: 'error', signal: expect.any(AbortSignal)});
    expect(new Headers(init?.headers).has('authorization')).toBe(false);
  });

  it('ignores an id or address sent by the browser', async () => {
    const mock = backendWith();
    await get('logo', '?v=11111111-1111-4111-8111-111111111111&url=https://evil.test/x.png');
    expect(mock.mock.calls.map(([url]) => String(url)).filter((url) => /evil|1111/.test(url))).toEqual([]);
  });

  it('answers 404 to a visitor without calling the backend', async () => {
    jar.get.mockReturnValue(undefined);
    const mock = backendWith();
    expect((await get('logo')).status).toBe(404);
    expect(mock).not.toHaveBeenCalled();
  });

  it.each([
    ['a customer', {role: 'CUSTOMER', permissions: owner.permissions}],
    ['a stylist', {role: 'STYLIST', permissions: owner.permissions}],
    ['an owner without read permission', {role: 'TENANT_ADMIN', permissions: []}],
    ['an owner who must change the password', {...owner, must_change_password: true}],
  ])('answers 404 to %s without reading the salon', async (_who, session) => {
    const mock = backendWith({session});
    expect((await get('logo')).status).toBe(404);
    expect(mock.mock.calls.map(([url]) => String(url))).toEqual(['http://backend.test/session']);
  });

  it.each<[string, string, Options]>([
    ['an unknown kind', 'constructor', {}],
    ['an image that is not set', 'banner', {}],
    ['a salon that cannot be read', 'logo', {salon: () => new Response(null, {status: 503})}],
    ['a file that is gone', 'logo', {link: () => new Response(null, {status: 404})}],
    ['an address that is not http', 'logo', {link: () => Response.json({url: 'file:///etc/passwd'})}],
    ['a file that is not a JPEG or PNG', 'logo', {image: () => new Response('<svg/>', {headers: {'Content-Type': 'image/svg+xml'}})}],
    ['storage that refuses', 'logo', {image: () => new Response(null, {status: 403})}],
    ['storage that fails', 'logo', {image: () => {throw new TypeError('redirect');}}],
  ])('answers 404 for %s', async (_what, kind, options) => {
    backendWith(options);
    expect((await get(kind)).status).toBe(404);
  });
});
