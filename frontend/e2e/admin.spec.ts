import {adminSignInUrl, backendRequests, expect, signInAs, signInAsAdmin, submitSignIn, test} from './fixtures';
import {ADMIN_ENTRY, ADMIN_URL, OTP, accounts} from './test-data';

const status = async (page: import('@playwright/test').Page, path: string) => (await page.goto(`${ADMIN_URL}${path}`))?.status();

test('the root, a wrong entry address and the dashboard are 404 for a visitor', async ({page}) => {
  for (const path of ['/', `/${'f'.repeat(64)}`, `/${ADMIN_ENTRY.slice(1)}`, '/login', '/dashboard', '/dashboard/users', '/dashboard/settings']) {
    expect(await status(page, path), path).toBe(404);
  }
});

test('a code that is not six digits is refused before the backend', async ({page, context}) => {
  await submitSignIn(page, adminSignInUrl, accounts.admin, {otp: '98765'});
  await expect(page.getByRole('alert').filter({hasText: 'Check your credentials.'})).toBeVisible();
  expect((await backendRequests(page)).filter((request) => request.body?.otp === '98765')).toEqual([]);
  expect(await context.cookies()).toEqual([]);
});

for (const role of ['customer', 'owner', 'stylist'] as const) {
  test(`an account with the ${role} role cannot sign in to administration`, async ({page, context}) => {
    await submitSignIn(page, adminSignInUrl, accounts[role], {otp: OTP});
    await expect(page.getByRole('alert').filter({hasText: 'Sign in failed.'})).toBeVisible();
    expect(await context.cookies()).toEqual([]);
    expect(await status(page, '/dashboard/tenants')).toBe(404);
  });
}

test('a web session does not open administration', async ({page}) => {
  await signInAs(page, 'owner');
  expect(await status(page, '/dashboard/tenants')).toBe(404);
});

test('the unreleased Overview is not linked or served', async ({page}) => {
  await signInAsAdmin(page);
  await expect(page.getByRole('link', {name: 'Salons & tenants'})).toBeVisible();
  await expect(page.getByRole('link', {name: 'Overview'})).toHaveCount(0);
  expect(await status(page, '/dashboard')).toBe(404);
});

test('the Super Admin signs in with a separate cookie, saves a plan and signs out', async ({page, context}) => {
  await signInAsAdmin(page);
  expect((await context.cookies()).map((cookie) => [cookie.name, cookie.httpOnly, cookie.sameSite])).toEqual([['salon_admin_session', true, 'Strict']]);

  await page.goto(`${ADMIN_URL}/dashboard/plans`);
  const edit = page.locator('form').filter({hasText: 'Edit record'});
  await edit.getByLabel('price').fill('1200');
  await edit.getByRole('button', {name: 'Save'}).click();
  await expect(edit.getByRole('status')).toHaveText('Saved.');

  await page.getByRole('button', {name: 'Sign out'}).click();
  await expect(page).toHaveURL(`${ADMIN_URL}/signed-out`);
  await expect(page.getByRole('heading', {name: 'Signed out'})).toBeVisible();
  expect(await page.content()).not.toContain(ADMIN_ENTRY);
  expect(await status(page, '/dashboard/tenants')).toBe(404);
});
