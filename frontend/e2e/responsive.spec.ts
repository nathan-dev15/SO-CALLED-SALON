import type {Locator, Page} from '@playwright/test';
import {adminSignInUrl, expect, hydrated, submitSignIn, test} from './fixtures';
import {ADMIN_URL, OTP, PAGE_CHECK_TOKEN, PASSWORD, accounts} from './test-data';

// Every screen of both apps at phone, tablet and desktop widths: viewport meta, no sideways page scroll, nothing
// cut off, 44px tap targets on phones, and the navigation and main action within reach. The `test` fixture also
// fails on a Content-Security-Policy violation. Screenshots, for looking at, go to playwright-report/responsive.
const widths = [390, 768, 1024, 1280];
const PHONE = 767;

type Screen = {
  name: string;
  path: string;
  /** Brings the screen into the state to check. */
  prepare?: (page: Page) => Promise<unknown>;
  /** What the visitor came to do, and the way on to other screens. Each must be reachable. */
  reach: (page: Page) => Locator[];
};

const button = (name: string | RegExp) => (page: Page) => page.getByRole('button', {name}).first();
const link = (name: string | RegExp) => (page: Page) => page.getByRole('link', {name}).first();
const all =
  (...locators: ((page: Page) => Locator)[]) =>
  (page: Page) =>
    locators.map((locator) => locator(page));

const header = [link('Discover'), link('For business'), link('Sign in')];

/** Chooses a service and a date, which enables the search for slots. */
const chooseService = async (page: Page) => {
  await hydrated(page);
  await page.getByLabel(/Haircut/).check();
  await page.getByLabel('Date').fill(new Date(Date.now() + 48 * 3_600_000).toISOString().slice(0, 10));
};

const reserveSlot = async (page: Page) => {
  await chooseService(page);
  await page.getByRole('button', {name: 'Find available slots'}).click();
  await page.getByRole('radio').check();
  await page.getByRole('button', {name: 'Reserve temporarily'}).click();
  await expect(page.getByRole('button', {name: 'Confirm appointment'})).toBeVisible();
};

const askForReset = async (page: Page) => {
  await hydrated(page);
  await page.getByLabel('Email').fill(accounts.owner);
  await page.getByRole('button', {name: 'Send reset link'}).click();
  await expect(page.getByText('If an account exists for that address')).toBeVisible();
};

const verify = async (page: Page) => {
  await hydrated(page);
  await page.getByRole('button', {name: 'Verify email'}).click();
  await expect(page.getByText('Your email address is verified.')).toBeVisible();
};

const setPassword = async (page: Page) => {
  await page.getByLabel('New password').fill(PASSWORD);
  await page.getByLabel('Repeat password').fill(PASSWORD);
  await page.getByRole('button', {name: 'Set password'}).click();
  await expect(page.getByRole('link', {name: 'Salon owner sign in'})).toBeVisible();
};

const publicScreens: Screen[] = [
  {name: 'home', path: '/', reach: all(button('Find salons'), link('Business portal'), ...header)},
  {name: 'for-salons', path: '/for-salons', reach: all(link('Business portal'), ...header)},
  {name: 'discover', path: '/discover', reach: all(button('Find salons'), link('View salon'), ...header)},
  {name: 'discover-no-match', path: '/discover?city=Nowhere', reach: all(link('Clear filters'), ...header)},
  {name: 'salon', path: '/salons/e2e-studio', reach: all(link('Book appointment'), link('← Discover'), ...header)},
  {name: 'salon-long-text', path: '/salons/e2e-spa', reach: all(link('Book appointment'), ...header)},
  {name: 'stylist', path: '/stylists/sty-1?salon=e2e-studio', reach: all(link(/Lime Test Studio/), ...header)},
  {name: 'not-found', path: '/no-such-page', reach: all(link('Discover salons'), ...header)},
  {name: 'login', path: '/login', reach: all(button('Sign in'), link('Forgot password?'), link('Create account'), link('Home'))},
  {name: 'register', path: '/register', reach: all(button('Register'), link(/Sign in/))},
  {name: 'owner-login', path: '/partner/login', reach: all(button('Sign in'), link('Forgot password?'), link('Home'))},
  {name: 'stylist-login', path: '/stylist/login', reach: all(button('Sign in'), link('Forgot password?'), link('Home'))},
  {name: 'verify-email', path: `/verify-email#token=${PAGE_CHECK_TOKEN}`, reach: all(button('Verify email'), link('Home'))},
  {name: 'verify-email-bad-link', path: '/verify-email', reach: all(link('Send a new verification email'), link('Home'))},
  {name: 'verify-email-done', path: `/verify-email#token=${PAGE_CHECK_TOKEN}`, prepare: verify, reach: all(link('Sign in'))},
  {name: 'verify-resend', path: '/verify-email/resend', reach: all(button('Send verification email'), link('Home'))},
  {name: 'password-forgot', path: '/password/forgot', reach: all(button('Send reset link'), link('Home'))},
  {name: 'password-reset', path: `/password/reset#token=${PAGE_CHECK_TOKEN}`, reach: all(button('Set password'), link('Home'))},
  {name: 'password-forgot-sent', path: '/password/forgot', prepare: askForReset, reach: all(link('Home'))},
  {name: 'password-reset-done', path: `/password/reset#token=${PAGE_CHECK_TOKEN}`, prepare: setPassword, reach: all(link('Salon owner sign in'), link('Stylist sign in'))},
  {name: 'password-reset-bad-link', path: '/password/reset', reach: all(link('Request a new link'), link('Home'))},
  {name: 'invitation-accept', path: `/invitation/accept#token=${PAGE_CHECK_TOKEN}`, reach: all(button('Set password'), link('Home'))},
  {name: 'invitation-bad-link', path: '/invitation/accept', reach: all(link('Home'))},
  {name: 'sign-out-unconfirmed', path: '/login/sign-out-unconfirmed', reach: all(link('Home'))},
  {name: 'admin-signed-out', path: `${ADMIN_URL}/signed-out`, reach: () => []},
  {name: 'admin-signed-out-unconfirmed', path: `${ADMIN_URL}/signed-out/unconfirmed`, reach: () => []},
  {name: 'admin-not-found', path: `${ADMIN_URL}/no-such-page`, reach: () => []},
  {name: 'admin-sign-in', path: adminSignInUrl, reach: all(button('Continue to security code'))},
];

/** A signed-in screen: the main action, plus the navigation and sign-out of the dashboard frame. */
const framed = (name: string, path: string, items: string[], primary: ((page: Page) => Locator)[] = [], prepare?: Screen['prepare']): Screen => ({
  name,
  path,
  prepare,
  reach: all(...primary, ...items.map((item) => (page: Page) => page.getByRole('navigation').getByRole('link', {name: item, exact: true})), button(path.startsWith(ADMIN_URL) ? 'Account menu' : 'Sign out')),
});

const customerMenu = ['Dashboard', 'My appointments', 'Profile', 'Discover salons'];
const ownerMenu = ['Salon profile', 'Branches', 'Categories', 'Services', 'Stylists', 'Working hours', 'Holidays', 'Stylist day off'];
const stylistMenu = ['Availability', 'Day off', 'My profile'];
const adminMenu = ['Salons & tenants', 'Users', 'Subscription plans', 'Subscriptions', 'Global categories', 'Audit logs', 'Notifications', 'Dynamic menus', 'System configuration', 'Reports & insights'];
const save = [button('Save')];
// The owner screens now add and edit in a side panel, so the panel's trigger is the main action.
const addService = [button('Add service')];
const addBranch = [button('Add branch')];
const addStylist = [button('Add stylist')];
const addHours = [button('Add hours')];
const addHoliday = [button('Add holiday')];
const editSalon = [button('Edit salon profile')];
const addDayOff = [button('Add day off'), button(/^Remove day off on/)];

const signedIn: {role: string; signIn: (page: Page) => Promise<unknown>; screens: Screen[]}[] = [
  {
    role: 'customer',
    signIn: async (page) => {
      await submitSignIn(page, '/login', accounts.fullCustomer);
      await expect(page).toHaveURL('/account');
    },
    screens: [
      framed('account', '/account', customerMenu, [link('Find a salon')]),
      framed('account-appointments', '/account/appointments', customerMenu, [button('Cancel'), link('Reschedule')]),
      framed('account-profile', '/account/profile', customerMenu, [button('Save profile')]),
      {name: 'book', path: '/book/e2e-studio', prepare: chooseService, reach: all(button('Find available slots'), ...header.slice(0, 2))},
      {name: 'book-hold', path: '/book/e2e-studio', prepare: reserveSlot, reach: all(button('Confirm appointment'), button('Release / restart'))},
    ],
  },
  {
    role: 'owner',
    signIn: async (page) => {
      await submitSignIn(page, '/partner/login', accounts.fullOwner);
      await expect(page).toHaveURL('/partner/salon');
    },
    screens: [
      framed('owner-salon', '/partner/salon', ownerMenu, editSalon),
      framed('owner-branches', '/partner/branches', ownerMenu, addBranch),
      framed('owner-categories', '/partner/categories', ownerMenu),
      framed('owner-services', '/partner/services', ownerMenu, addService),
      framed('owner-stylists', '/partner/stylists', ownerMenu, addStylist),
      framed('owner-working-hours', '/partner/working-hours', ownerMenu, addHours),
      framed('owner-holidays', '/partner/holidays', ownerMenu, addHoliday),
      framed('owner-stylist-day-off', '/partner/stylist-day-off', ownerMenu, addDayOff),
      {name: 'owner-not-found', path: '/partner/secrets', reach: all(link('Discover salons'))},
    ],
  },
  {
    role: 'stylist',
    signIn: async (page) => {
      await submitSignIn(page, '/stylist/login', accounts.fullStylist);
      await expect(page).toHaveURL('/stylist/availability');
    },
    screens: [framed('stylist-availability', '/stylist/availability', stylistMenu, save), framed('stylist-profile', '/stylist/profile', stylistMenu, save), framed('stylist-day-off', '/stylist/day-off', stylistMenu, addDayOff)],
  },
  {
    role: 'admin',
    signIn: async (page) => {
      await submitSignIn(page, adminSignInUrl, accounts.fullAdmin, {otp: OTP});
      await expect(page).toHaveURL(`${ADMIN_URL}/dashboard/tenants`);
    },
    screens: [
      framed('admin-salons', `${ADMIN_URL}/dashboard/tenants`, adminMenu, [button('Create salon'), button('Approve'), button('Resend invitation')]),
      framed('admin-salons-edit', `${ADMIN_URL}/dashboard/tenants`, adminMenu, save, async (page) => {
        await hydrated(page);
        await page.getByText('Edit details').first().click();
      }),
      framed('admin-users', `${ADMIN_URL}/dashboard/users`, adminMenu),
      framed('admin-plans', `${ADMIN_URL}/dashboard/plans`, adminMenu, save),
      framed('admin-subscriptions', `${ADMIN_URL}/dashboard/subscriptions`, adminMenu),
      framed('admin-categories', `${ADMIN_URL}/dashboard/categories`, adminMenu, save),
      framed('admin-audit', `${ADMIN_URL}/dashboard/audit`, adminMenu),
      framed('admin-reports', `${ADMIN_URL}/dashboard/reports`, adminMenu),
      framed('admin-settings', `${ADMIN_URL}/dashboard/settings`, adminMenu),
    ],
  },
];

/** What a person on this screen would find wrong with the layout. */
function layoutProblems({width, phone}: {width: number; phone: boolean}) {
  const problems: string[] = [];
  const describe = (element: Element) => `<${element.tagName.toLowerCase()}> "${(element.getAttribute('name') ?? element.textContent ?? '').trim().slice(0, 40)}"`;
  if (!/width=device-width/.test(document.querySelector('meta[name="viewport"]')?.getAttribute('content') ?? '')) problems.push('no device-width viewport');
  if (document.documentElement.scrollWidth > width) problems.push(`the page scrolls sideways: ${document.documentElement.scrollWidth}px wide`);
  // Inside a box that scrolls on its own, content may be wider than the screen.
  const scrolls = (element: Element) => {
    for (let parent = element.parentElement; parent && parent !== document.body; parent = parent.parentElement) {
      if (/auto|scroll/.test(getComputedStyle(parent).overflowX)) return true;
    }
    return false;
  };
  for (const element of document.body.querySelectorAll('main *, header *, aside *, footer *')) {
    const box = element.getBoundingClientRect();
    if (box.width && box.right > width + 1 && !scrolls(element)) problems.push(`${describe(element)} is cut off at ${Math.round(box.right)}px`);
  }
  if (phone) {
    for (const control of document.querySelectorAll<HTMLElement>('a[href], button, input:not([type=hidden]), select, textarea, summary')) {
      // A checkbox or radio button is tapped through its label.
      const target = control.matches('[type=checkbox], [type=radio]') ? (control.closest('label') ?? control) : control;
      const box = target.getBoundingClientRect();
      if (box.height && (box.height < 43.5 || box.width < 43.5)) problems.push(`${describe(control)} is a ${Math.round(box.width)}x${Math.round(box.height)}px tap target`);
    }
  }
  return [...new Set(problems)].slice(0, 12);
}

async function check(page: Page, screen: Screen, width: number) {
  // A change of fragment alone does not reload, so every screen starts from a blank page.
  await page.goto('about:blank');
  await page.goto(screen.path);
  await expect(page.getByRole('heading').first()).toBeVisible();
  // The password form appears only once the script has read the token from the address.
  if (/^\/(password\/reset|invitation\/accept)#token=/.test(screen.path)) await expect(page.getByLabel('New password')).toBeVisible();
  await screen.prepare?.(page);
  await page.waitForLoadState('networkidle');
  // The caret is left alone: hiding it adds a style to inputs, which React reports if it has not hydrated yet.
  await page.screenshot({path: `playwright-report/responsive/${width}/${screen.name}.png`, fullPage: true, caret: 'initial'});
  expect.soft(await page.evaluate(layoutProblems, {width, phone: width <= PHONE}), `${screen.name} at ${width}px`).toEqual([]);
  for (const target of screen.reach(page)) {
    // A trial click scrolls to the element and proves that it is visible, enabled and not covered.
    await expect.soft(target, `${screen.name} at ${width}px`).toBeVisible({timeout: 5_000});
    if (await target.isVisible()) await expect.soft(target.click({trial: true, timeout: 5_000}), `${screen.name} at ${width}px`).resolves.toBeUndefined();
  }
}

for (const width of widths) {
  test.describe(`at ${width}px`, () => {
    // Below desktop width the browser behaves as a mobile one: without the viewport meta it would zoom out.
    test.use({viewport: {width, height: 844}, isMobile: width < 1280, hasTouch: width < 1280});

    test('public, sign-in, password, invitation and error screens fit', async ({page}) => {
      test.setTimeout(600_000);
      for (const screen of publicScreens) await check(page, screen, width);
    });

    for (const {role, signIn, screens} of signedIn) {
      test(`${role} screens fit`, async ({page}) => {
        test.setTimeout(600_000);
        await signIn(page);
        for (const screen of screens) await check(page, screen, width);
      });
    }
  });
}
