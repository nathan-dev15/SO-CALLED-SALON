import {adminSignInUrl, expect, hydrated, test, watchPolicy} from './fixtures';

// These run against `next dev`, so HSTS is absent here; the unit tests cover the production headers.
for (const [app, url] of [['web', '/login'], ['admin', adminSignInUrl]] as const) {
  test(`${app} sends a Content-Security-Policy and a Permissions-Policy`, async ({page}) => {
    const headers = (await page.goto(url))!.headers();
    expect(headers['content-security-policy']).toContain("default-src 'self'");
    expect(headers['content-security-policy']).toContain("frame-ancestors 'none'");
    expect(headers['permissions-policy']).toBe('camera=(), microphone=(), geolocation=(), payment=(), usb=()');
    expect(headers['x-frame-options']).toBe('DENY');
  });
}

for (const [app, url] of [['web', '/login'], ['admin', adminSignInUrl]] as const) {
  test(`${app} blocks an injected inline handler, which does not carry the nonce`, async ({browser}) => {
    // A separate context, because this test breaks the policy on purpose.
    const context = await browser.newContext();
    const violations = await watchPolicy(context);
    const page = await context.newPage();
    await page.goto(url);
    await hydrated(page);
    const ran = await page.evaluate(() => {
      const target = window as typeof window & {injected?: boolean};
      document.body.setAttribute('onclick', 'window.injected = true');
      document.body.click();
      return target.injected === true;
    });
    expect(ran).toBe(false);
    await expect.poll(() => violations.length).toBeGreaterThan(0);
    await context.close();
  });
}

test('web scripts need a nonce that changes with every request', async ({page}) => {
  const scriptSources = async () => (await page.goto('/'))!.headers()['content-security-policy'].split('; ').find((directive) => directive.startsWith('script-src'))!;
  const first = await scriptSources();
  expect(first).toMatch(/'nonce-[^']+'/);
  expect(first).not.toContain("'unsafe-inline'");
  expect(await scriptSources()).not.toBe(first);
});
