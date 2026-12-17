import {expect, roles, signInAs, submitSignIn, test} from './fixtures';
import {accounts} from './test-data';

for (const role of Object.keys(roles) as (keyof typeof roles)[]) {
  test(`${role} signs in, reaches their own area and signs out`, async ({page, context}) => {
    await signInAs(page, role);
    expect((await context.cookies()).map((cookie) => cookie.name)).toEqual(['salon_session']);

    await page.getByRole('button', {name: 'Sign out'}).click();
    await expect(page).toHaveURL('/');
    expect(await context.cookies()).toEqual([]);
    expect((await page.goto(roles[role].home))?.status()).toBe(404);
  });
}

const wrongRole = [
  ['owner', '/login', accounts.owner],
  ['customer', '/partner/login', accounts.customer],
  ['stylist', '/partner/login', accounts.stylist],
  ['owner', '/stylist/login', accounts.owner],
  ['admin', '/login', accounts.admin],
  ['admin', '/partner/login', accounts.admin],
] as const;

for (const [who, login, email] of wrongRole) {
  test(`${who} account is refused at ${login}`, async ({page, context}) => {
    await submitSignIn(page, login, email);
    await expect(page.getByRole('alert').filter({hasText: 'Sign in failed.'})).toBeVisible();
    await expect(page).toHaveURL(login);
    expect(await context.cookies()).toEqual([]);
  });
}

test('a wrong password is refused', async ({page, context}) => {
  await submitSignIn(page, '/login', accounts.customer, {password: 'not-the-password'});
  await expect(page.getByRole('alert').filter({hasText: 'Sign in failed.'})).toBeVisible();
  expect(await context.cookies()).toEqual([]);
});

const otherAreas = {
  customer: ['/partner/dashboard', '/partner/staff', '/stylist/dashboard'],
  owner: ['/account', '/account/appointments', '/account/profile', '/stylist/dashboard'],
  stylist: ['/account', '/partner/dashboard', '/partner/stylist-calendar'],
} as const;

for (const role of Object.keys(otherAreas) as (keyof typeof otherAreas)[]) {
  test(`a signed-in ${role} cannot open another role's pages`, async ({page}) => {
    await signInAs(page, role);
    for (const path of otherAreas[role]) {
      expect((await page.goto(path))?.status(), path).toBe(404);
    }
  });
}

test('a visitor cannot open any signed-in page', async ({page}) => {
  for (const path of ['/account', '/account/appointments', '/account/profile', '/partner/dashboard', '/stylist/dashboard']) {
    expect((await page.goto(path))?.status(), path).toBe(404);
  }
});

test('signing in again revokes the old token', async ({page, context}) => {
  await signInAs(page, 'customer');
  const [old] = await context.cookies();
  await signInAs(page, 'customer');
  await context.clearCookies();
  await context.addCookies([old]);
  expect((await page.goto('/account'))?.status()).toBe(404);
});

test('a sign-out the backend does not confirm is reported', async ({page, context}) => {
  await submitSignIn(page, '/login', accounts.stuck);
  await expect(page).toHaveURL('/account');
  await page.getByRole('button', {name: 'Sign out'}).click();
  await expect(page).toHaveURL('/login/sign-out-unconfirmed');
  await expect(page.getByRole('heading', {name: 'Sign-out not confirmed'})).toBeVisible();
  expect(await context.cookies()).toEqual([]);
});
