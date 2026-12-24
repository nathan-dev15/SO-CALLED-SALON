import {expect, test} from './fixtures';
import {WEB_URL} from './test-data';

// SITE_URL is set to the test server's address in playwright.config.ts.
test('robots.txt keeps private screens out of search and points to the sitemap', async ({request}) => {
  const response = await request.get('/robots.txt');
  expect(response.status()).toBe(200);
  const text = await response.text();
  for (const path of ['/partner/', '/stylist/', '/account', '/book/']) expect(text).toContain(`Disallow: ${path}\n`);
  // A rule for "/stylist" would also hide the public /stylists/<id> pages.
  expect(text).not.toMatch(/Disallow: \/stylist\r?\n/);
  expect(text).toContain(`Sitemap: ${WEB_URL}/sitemap.xml`);
});

test('sitemap.xml lists the public pages and the listed salons, and nothing private', async ({request}) => {
  const response = await request.get('/sitemap.xml');
  expect(response.status()).toBe(200);
  expect(response.headers()['content-type']).toContain('xml');
  const text = await response.text();
  for (const path of ['/discover', '/for-salons', '/salons/e2e-studio']) expect(text).toContain(`<loc>${WEB_URL}${path}</loc>`);
  expect(text).not.toMatch(/\/(partner|account|book|login|register)/);
});
