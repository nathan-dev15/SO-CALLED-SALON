import {afterEach, describe, expect, it, vi} from 'vitest';
import robots from './robots';

afterEach(() => vi.unstubAllEnvs());

describe('robots.txt', () => {
  it('keeps private screens out of search, but not the public stylist pages', () => {
    const rules = robots().rules as {allow: string; disallow: string[]};
    expect(rules.allow).toBe('/');
    expect(rules.disallow).toEqual(expect.arrayContaining(['/partner/', '/stylist/', '/account', '/book/', '/login', '/register']));
    // Rules match by prefix, so '/stylist' would also hide '/stylists/<id>'.
    expect(rules.disallow).not.toContain('/stylist');
    expect(rules.disallow.some((path) => '/stylists/sty-1'.startsWith(path))).toBe(false);
    expect(rules.disallow.some((path) => '/salons/salon-1'.startsWith(path))).toBe(false);
  });

  it('points to the sitemap only when SITE_URL is set', () => {
    vi.stubEnv('SITE_URL', '');
    expect(robots().sitemap).toBeUndefined();
    vi.stubEnv('SITE_URL', 'https://salons.example.com/ignored/path');
    expect(robots().sitemap).toBe('https://salons.example.com/sitemap.xml');
  });
});
