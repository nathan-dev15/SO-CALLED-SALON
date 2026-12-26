import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {getHomeConfig, defaultHomeConfig} from '../../features/marketing/home-config';
import {GET} from './route';

vi.mock('../../features/marketing/home-config', async (original) => ({...(await original<object>()), getHomeConfig: vi.fn()}));

const URL_ = 'https://files.example.test/banner.png';
const banner = (url: string | null) => vi.mocked(getHomeConfig).mockResolvedValue({...defaultHomeConfig, promo_banner_url: url});
const storage = vi.fn<typeof fetch>();
const image = (type: string, status = 200) => storage.mockResolvedValue(new Response('bytes', {status, headers: {'Content-Type': type}}));

beforeEach(() => {
  banner(URL_);
  vi.stubGlobal('fetch', storage);
});
afterEach(() => {
  vi.unstubAllGlobals();
  storage.mockReset();
});

describe('GET /home-banner', () => {
  it('serves the chosen image from our own origin, following no redirect', async () => {
    image('image/png; charset=binary');
    const answer = await GET();
    expect(answer.status).toBe(200);
    expect(answer.headers.get('content-type')).toBe('image/png');
    expect(answer.headers.get('cache-control')).toBe('public, max-age=60');
    expect(await answer.text()).toBe('bytes');
    expect(storage).toHaveBeenCalledWith(URL_, expect.objectContaining({redirect: 'error'}));
  });

  it('is 404 when no banner is set, and asks storage for nothing', async () => {
    banner(null);
    expect((await GET()).status).toBe(404);
    expect(storage).not.toHaveBeenCalled();
  });

  it.each([['text/html', 200], ['image/svg+xml', 200], ['image/png', 403]])('is 404 for a %s answer with status %i', async (type, status) => {
    image(type, status);
    expect((await GET()).status).toBe(404);
  });

  it('is 404 when storage cannot be reached', async () => {
    storage.mockRejectedValue(new TypeError('fetch failed'));
    expect((await GET()).status).toBe(404);
  });
});
