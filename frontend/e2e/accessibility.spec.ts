import AxeBuilder from '@axe-core/playwright';
import type {Page} from '@playwright/test';
import {accessibilityBaseline} from './accessibility-baseline';
import {adminSignInUrl, expect, hydrated, submitSignIn, test} from './fixtures';
import {ADMIN_URL, OTP, accounts} from './test-data';

// axe-core on the main screens of both apps. Serious and critical violations fail the test,
// except the rules recorded for that screen in ./accessibility-baseline.ts (known UI defects).
type Screens = Record<string, string>;

const publicScreens: Screens = {
  home: '/',
  discover: '/discover',
  salon: '/salons/e2e-studio',
  stylist: '/stylists/sty-1?salon=e2e-studio',
  login: '/login',
  register: '/register',
  'owner-login': '/partner/login',
  'stylist-login': '/stylist/login',
  'password-forgot': '/password/forgot',
  'verify-email-bad-link': '/verify-email',
  'verify-email-resend': '/verify-email/resend',
  'admin-sign-in': adminSignInUrl,
};

const signedIn: {role: string; url: string; email: string; home: string; otp?: string; screens: Screens}[] = [
  {
    role: 'customer',
    url: '/login',
    email: accounts.fullCustomer,
    home: '/account',
    screens: {account: '/account', 'account-appointments': '/account/appointments', 'account-profile': '/account/profile', book: '/book/e2e-studio'},
  },
  {
    role: 'owner',
    url: '/partner/login',
    email: accounts.fullOwner,
    home: '/partner/salon',
    screens: Object.fromEntries(
      ['salon', 'branches', 'categories', 'services', 'stylists', 'working-hours', 'holidays', 'stylist-day-off'].map((name) => [`owner-${name}`, `/partner/${name}`]),
    ),
  },
  {
    role: 'stylist',
    url: '/stylist/login',
    email: accounts.fullStylist,
    home: '/stylist/availability',
    screens: {'stylist-availability': '/stylist/availability', 'stylist-profile': '/stylist/profile', 'stylist-day-off': '/stylist/day-off'},
  },
  {
    role: 'admin',
    url: adminSignInUrl,
    email: accounts.fullAdmin,
    home: `${ADMIN_URL}/dashboard`,
    otp: OTP,
    screens: {
      'admin-overview': `${ADMIN_URL}/dashboard`,
      ...Object.fromEntries(
        ['tenants', 'users', 'plans', 'subscriptions', 'categories', 'audit', 'reports', 'settings'].map((name) => [
          `admin-${name}`,
          `${ADMIN_URL}/dashboard/${name}`,
        ]),
      ),
    },
  },
];

async function check(page: Page, screens: Screens) {
  for (const [name, path] of Object.entries(screens)) {
    await page.goto(path);
    await expect(page.getByRole('heading').first()).toBeVisible();
    await hydrated(page);
    await page.waitForLoadState('networkidle');
    const {violations} = await new AxeBuilder({page}).analyze();
    const known = accessibilityBaseline[name] ?? [];
    const found = violations.filter((violation) => violation.impact === 'serious' || violation.impact === 'critical');
    // Listed in the report, so that known defects stay visible.
    for (const {id, impact, nodes} of found) {
      test.info().annotations.push({type: 'axe', description: `${name}: ${id} (${impact}, ${nodes.length} element(s))`});
    }
    expect
      .soft(
        found.filter(({id}) => !known.includes(id)).map(({id, help, nodes}) => ({id, help, targets: nodes.map((node) => node.target.join(' '))})),
        `${name}: new serious or critical violations`,
      )
      .toEqual([]);
    // A fixed defect must leave the baseline, so that it cannot come back unnoticed.
    expect.soft(known.filter((rule) => !found.some(({id}) => id === rule)), `${name}: fixed; remove from the baseline`).toEqual([]);
  }
}

test('public and sign-in screens have no new serious accessibility violations', async ({page}) => {
  test.setTimeout(600_000);
  await check(page, publicScreens);
});

for (const {role, url, email, home, otp, screens} of signedIn) {
  test(`${role} screens have no new serious accessibility violations`, async ({page}) => {
    test.setTimeout(600_000);
    await submitSignIn(page, url, email, {otp});
    await expect(page).toHaveURL(home);
    await check(page, screens);
  });
}
