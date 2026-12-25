import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {backend} from '../../../../lib/backend';
import {getSession} from '../../../../lib/session';
import {GET} from './route';

vi.mock('../../../../lib/backend', () => ({backend: vi.fn()}));
vi.mock('../../../../lib/session', () => ({cookieName: 'session', getSession: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => ({get: () => ({value: 'token'})})}));

const call = () => GET(undefined as never, {params: Promise.resolve({id: 'abc'})});
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.settings.read']};

describe('promo banner preview', () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    vi.mocked(getSession).mockResolvedValue(admin as never);
    vi.mocked(backend).mockResolvedValue(Response.json({url: 'https://files.example.test/b.png'}) as never);
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {vi.unstubAllGlobals(); vi.resetAllMocks();});

  it('follows the link the API returns and streams the image', async () => {
    fetchMock.mockResolvedValue(new Response('png', {headers: {'content-type': 'image/png'}}));
    const response = await call();
    expect(response.status).toBe(200);
    expect(response.headers.get('content-type')).toBe('image/png');
    expect(fetchMock.mock.calls[0]?.[0]).toBe('https://files.example.test/b.png');
  });

  it('is 404 for a file that is not an image', async () => {
    fetchMock.mockResolvedValue(new Response('x', {headers: {'content-type': 'text/html'}}));
    expect((await call()).status).toBe(404);
  });

  it('is 404, without asking the API, for anyone but a Super Admin', async () => {
    vi.mocked(getSession).mockResolvedValue(null as never);
    expect((await call()).status).toBe(404);
    expect(backend).not.toHaveBeenCalled();
  });
});
