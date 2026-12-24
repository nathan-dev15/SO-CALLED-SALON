import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {siteUrl} from '../features/marketing/site';
import {getMarketplace} from '../features/marketplace/repository';
import sitemap from './sitemap';

vi.mock('../features/marketplace/repository', () => ({getMarketplace: vi.fn()}));

const salon = (id: string) => ({id, name: id, city: 'Chennai', area: '', description: '', rating: null, services: [], stylists: []});
const data = (over: Partial<Awaited<ReturnType<typeof getMarketplace>>> = {}) =>
  vi.mocked(getMarketplace).mockResolvedValue({salons: [salon('a-1'), salon('b 2')], demo: false, error: false, ...over});

beforeEach(() => data());
afterEach(() => vi.unstubAllEnvs());

describe('sitemap', () => {
  it('is empty until SITE_URL is set, because it needs full addresses', async () => {
    vi.stubEnv('SITE_URL', '');
    expect(await sitemap()).toEqual([]);
    expect(getMarketplace).not.toHaveBeenCalled();
  });

  it('lists the public pages and one page for each listed salon', async () => {
    vi.stubEnv('SITE_URL', 'https://salons.example.com');
    expect((await sitemap()).map((entry) => entry.url)).toEqual([
      'https://salons.example.com',
      'https://salons.example.com/discover',
      'https://salons.example.com/for-salons',
      'https://salons.example.com/salons/a-1',
      'https://salons.example.com/salons/b%202',
    ]);
  });

  it.each([['salon data is unavailable', {error: true, salons: []}], ['the data is demo data', {demo: true}]])('lists only the fixed pages when %s', async (_name, over) => {
    vi.stubEnv('SITE_URL', 'https://salons.example.com');
    data(over);
    expect(await sitemap()).toHaveLength(3);
  });
});

describe('siteUrl', () => {
  it.each([
    ['https://salons.example.com/', 'https://salons.example.com'],
    ['http://localhost:3000', 'http://localhost:3000'],
    ['http://salons.example.com', undefined],
    ['javascript:alert(1)', undefined],
    ['not a url', undefined],
    ['', undefined],
  ])('reads %o as %o', (value, expected) => {
    vi.stubEnv('SITE_URL', value);
    expect(siteUrl()).toBe(expected);
  });
});
