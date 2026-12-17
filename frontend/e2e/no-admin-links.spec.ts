import type {Page} from '@playwright/test';
import {expect, signInAs, test} from './fixtures';
import {ADMIN_ENTRY, ADMIN_URL} from './test-data';

const forbidden = [ADMIN_URL, 'localhost:3001', ADMIN_ENTRY, '/admin', 'super_admin', 'SUPER_ADMIN'];

async function expectNoAdminLinks(page: Page, paths: string[]) {
  for (const path of paths) {
    await page.goto(path);
    const targets = await page.locator('a[href], form[action]').evaluateAll((elements) => elements.map((element) => element.getAttribute('href') ?? element.getAttribute('action') ?? ''));
    // A dashboard link is allowed only inside the partner and stylist portals.
    expect(targets.filter((target) => target === '/dashboard' || target.startsWith('/dashboard/')), path).toEqual([]);
    const html = await page.content();
    expect(forbidden.filter((text) => html.includes(text)), path).toEqual([]);
  }
}

test('public pages have no administration links', async ({page}) => {
  await expectNoAdminLinks(page, ['/', '/discover', '/salons/e2e-studio', '/stylists/sty-1?salon=e2e-studio', '/login', '/register', '/partner/login', '/stylist/login', '/password/forgot', '/verify-email', '/verify-email/resend', '/password/reset', '/invitation/accept']);
});

const signedInPages = {
  customer: ['/account', '/account/appointments', '/account/profile', '/book/e2e-studio'],
  owner: ['/partner/salon', '/partner/services', '/partner/stylists'],
  stylist: ['/stylist/availability', '/stylist/profile'],
};

for (const role of Object.keys(signedInPages) as (keyof typeof signedInPages)[]) {
  test(`${role} pages have no administration links`, async ({page}) => {
    await signInAs(page, role);
    await expectNoAdminLinks(page, signedInPages[role]);
  });
}

test('the web app serves no administration routes', async ({page}) => {
  for (const path of ['/admin', '/dashboard', '/signed-out', `/${ADMIN_ENTRY}`]) {
    expect((await page.goto(path))?.status(), path).toBe(404);
  }
});
