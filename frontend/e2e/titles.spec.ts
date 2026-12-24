import type {Page} from '@playwright/test';
import {adminSignInUrl, expect, signInAs, signInAsAdmin, test} from './fixtures';
import {ADMIN_ENTRY, ADMIN_URL, WEB_URL} from './test-data';

/** What a refused or hidden address may be called: neither says what is there. */
const DEFAULT_TITLES = ['SO-CALLED SALON', 'Page not found | SO-CALLED SALON'];

const titleOf = async (page: Page, path: string, status = 200) => {
  expect((await page.goto(path))?.status(), path).toBe(status);
  return page.title();
};

test('pages name themselves in the title', async ({page}) => {
  for (const [path, title] of [
    ['/', 'SO-CALLED SALON'],
    ['/discover', 'Discover salons | SO-CALLED SALON'],
    ['/for-salons', 'For salon owners | SO-CALLED SALON'],
    ['/partner/login', 'Salon owner sign in | SO-CALLED SALON'],
    ['/password/forgot', 'Forgot your password | SO-CALLED SALON'],
    ['/salons/e2e-studio', 'Lime Test Studio | SO-CALLED SALON'],
    ['/stylists/sty-1?salon=e2e-studio', 'Test Stylist | SO-CALLED SALON'],
  ]) {
    expect(await titleOf(page, path), path).toBe(title);
  }
  expect(await titleOf(page, '/no-such-page', 404)).toBe('Page not found | SO-CALLED SALON');
  await signInAs(page, 'owner');
  await expect(page).toHaveTitle('Salon profile | SO-CALLED SALON');
});

test('a screen a visitor may not open does not give its name away', async ({page}) => {
  for (const path of ['/partner/services', '/stylist/profile', '/account/profile']) {
    expect(DEFAULT_TITLES, path).toContain(await titleOf(page, `${WEB_URL}${path}`, 404));
  }
  // In administration every miss must look the same, whether the address exists or not.
  const missing = await titleOf(page, `${ADMIN_URL}/no-such-page`, 404);
  for (const path of ['/', `/${'f'.repeat(64)}`, '/dashboard/tenants', '/dashboard/users', '/dashboard']) {
    expect(await titleOf(page, `${ADMIN_URL}${path}`, 404), path).toBe(missing);
  }
});

test('administration titles never carry the entry token', async ({page}) => {
  const titles = [await titleOf(page, adminSignInUrl)];
  expect(titles[0]).toBe('Administration sign in | SO-CALLED SALON');
  await signInAsAdmin(page);
  await expect(page).toHaveTitle('Salons & tenants | SO-CALLED SALON');
  titles.push(await page.title(), await titleOf(page, `${ADMIN_URL}/signed-out`));
  for (const title of titles) expect(title).not.toContain(ADMIN_ENTRY.slice(0, 8));
});
