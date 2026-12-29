import {createServer} from 'node:http';
import type {AddressInfo} from 'node:net';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {GET} from './route';

const BACKEND = 'http://backend.test/public/salons';
const LOGO = 'https://files.example.test/logo.png';
const BANNER = 'https://files.example.test/banner.jpg';
const salon = {id: 'salon-1', name: 'Test Salon', logo_url: LOGO as string | null, banner_url: BANNER as string | null};

const fetchMock = vi.fn<typeof fetch>();
const serve = (replies: Record<string, () => Response>) =>
  fetchMock.mockImplementation(async (input) => replies[String(input)]?.() ?? new Response(null, {status: 404}));
const picture = (type: string, status = 200) => () => new Response('bytes', {status, headers: {'Content-Type': type}});
const get = (id: string, kind: string, query = '') =>
  GET(new Request(`http://web.test/salon-image/x/y${query}`), {params: Promise.resolve({id, kind})});
const asked = () => fetchMock.mock.calls.map(([input]) => String(input));

beforeEach(() => {
  vi.stubEnv('MARKETPLACE_DEMO', 'false');
  vi.stubEnv('API_BASE_URL', 'http://backend.test');
  vi.stubEnv('API_MARKETPLACE_PATH', '/public/salons');
  vi.stubGlobal('fetch', fetchMock);
});

describe('GET /salon-image/{id}/{kind}', () => {
  it.each([
    ['logo', LOGO, 'image/png; charset=binary', 'image/png'],
    ['banner', BANNER, 'image/jpeg', 'image/jpeg'],
  ])('streams the %s from our own origin', async (kind, url, sent, type) => {
    serve({[`${BACKEND}/salon-1`]: () => Response.json(salon), [url]: picture(sent)});
    const answer = await get('salon-1', kind);
    expect(answer.status).toBe(200);
    expect(answer.headers.get('content-type')).toBe(type);
    expect(answer.headers.get('cache-control')).toBe('public, max-age=60');
    expect(await answer.text()).toBe('bytes');
    expect(asked()).toEqual([`${BACKEND}/salon-1`, url]);
    expect(fetchMock).toHaveBeenLastCalledWith(url, expect.objectContaining({redirect: 'error', signal: expect.any(AbortSignal)}));
  });

  it.each([
    ['null', {...salon, logo_url: null}],
    ['missing', {id: 'salon-1'}],
    ['malformed', {...salon, logo_url: 'file:///etc/passwd'}],
  ])('is 404 when the logo is %s, and asks storage for nothing', async (_label, body) => {
    serve({[`${BACKEND}/salon-1`]: () => Response.json(body)});
    expect((await get('salon-1', 'logo')).status).toBe(404);
    expect(asked()).toEqual([`${BACKEND}/salon-1`]);
  });

  it('is 404 for an unknown salon', async () => {
    serve({});
    expect((await get('salon-9', 'logo')).status).toBe(404);
    expect(asked()).toEqual([`${BACKEND}/salon-9`]);
  });

  it.each([
    ['salon-1', 'avatar'],
    ['salon-1', 'constructor'],
    ['../admin', 'logo'],
    ['salon-1?x=1', 'logo'],
    ['https://evil.example.test/a.png', 'logo'],
    ['', 'logo'],
  ])('is 404 for %j / %j without calling the backend', async (id, kind) => {
    expect((await get(id, kind)).status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('ignores an address or upload id sent by the browser', async () => {
    serve({[`${BACKEND}/salon-1`]: () => Response.json(salon), [LOGO]: picture('image/png')});
    await get('salon-1', 'logo', '?url=https://evil.example.test/a.png&upload_id=7');
    expect(asked()).toEqual([`${BACKEND}/salon-1`, LOGO]);
  });

  it.each([
    ['text/html', 200],
    ['image/svg+xml', 200],
    ['image/webp', 200],
    ['image/png', 403],
  ])('is 404 for a %s answer from storage with status %i', async (type, status) => {
    serve({[`${BACKEND}/salon-1`]: () => Response.json(salon), [LOGO]: picture(type, status)});
    expect((await get('salon-1', 'logo')).status).toBe(404);
  });

  it.each([
    ['answers 500', () => new Response(null, {status: 500})],
    ['answers something that is not JSON', () => new Response('<html>')],
    ['cannot be reached', () => { throw new TypeError('fetch failed'); }],
  ])('is 404 when the backend %s', async (_label, reply) => {
    serve({[`${BACKEND}/salon-1`]: reply});
    expect((await get('salon-1', 'logo')).status).toBe(404);
  });

  it('is 404 when storage cannot be reached', async () => {
    serve({[`${BACKEND}/salon-1`]: () => Response.json(salon), [LOGO]: () => { throw new TypeError('fetch failed'); }});
    expect((await get('salon-1', 'logo')).status).toBe(404);
  });

  it('refuses a real redirect from storage', async () => {
    vi.unstubAllGlobals();
    const paths: string[] = [];
    const server = createServer((request, response) => {
      paths.push(request.url ?? '');
      if (request.url === '/moved.png') response.writeHead(302, {Location: '/target.png'}).end();
      else if (request.url === '/target.png') response.writeHead(200, {'Content-Type': 'image/png'}).end('bytes');
      else response.writeHead(200, {'Content-Type': 'application/json'}).end(JSON.stringify({logo_url: `${origin}/moved.png`, banner_url: `${origin}/target.png`}));
    });
    await new Promise<void>((done) => server.listen(0, '127.0.0.1', done));
    const origin = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
    vi.stubEnv('API_BASE_URL', origin);
    try {
      expect((await get('salon-1', 'logo')).status).toBe(404);
      expect(paths).toEqual(['/public/salons/salon-1', '/moved.png']);
      // The same server without the redirect does serve, so the 404 above is the redirect.
      const direct = await get('salon-1', 'banner');
      expect(direct.status).toBe(200);
      expect(await direct.text()).toBe('bytes');
    } finally {
      server.closeAllConnections();
      server.close();
    }
  });
});
