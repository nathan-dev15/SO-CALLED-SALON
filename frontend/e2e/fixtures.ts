import {test as base, expect, type BrowserContext, type Page} from '@playwright/test';
import {ADMIN_ENTRY, ADMIN_URL, MOCK_URL, OTP, PASSWORD, accounts} from './test-data';

/** Collects Content-Security-Policy and Permissions-Policy complaints from every page of a context. */
export async function watchPolicy(context: BrowserContext) {
  const violations: string[] = [];
  await context.addInitScript(() =>
    document.addEventListener('securitypolicyviolation', (event) =>
      console.error(`Content Security Policy violation: ${event.violatedDirective} ${event.blockedURI}`),
    ),
  );
  context.on('console', (message) => {
    if (/content security policy|permissions.policy/i.test(message.text())) violations.push(message.text());
  });
  return violations;
}

/** Every test fails if a page it opened broke a security policy. */
export const test = base.extend<{policyCheck: void}>({
  policyCheck: [
    async ({context}, use) => {
      const violations = await watchPolicy(context);
      await use();
      expect(violations, 'security policy violations').toEqual([]);
    },
    {auto: true},
  ],
});
export {expect};

/** Waits until React has attached to the page; clicks before that can be lost. */
export async function hydrated(page: Page) {
  await page.waitForFunction(() =>
    [...document.querySelectorAll('input, button, a')].some((element) => Object.keys(element).some((key) => key.startsWith('__reactProps'))),
  );
}

export async function submitSignIn(page: Page, url: string, email: string, {password = PASSWORD, otp}: {password?: string; otp?: string} = {}) {
  await page.goto(url);
  await hydrated(page);
  await page.getByLabel('Email').fill(email);
  await page.locator('input[name="password"]').fill(password);
  if (otp !== undefined) {
    await page.getByRole('button', {name: 'Continue to security code'}).click();
    await page.getByLabel('Authenticator code').fill(otp);
  }
  await page.getByRole('button', {name: 'Sign in'}).click();
}

export const roles = {
  customer: {login: '/login', home: '/account', email: accounts.customer},
  owner: {login: '/partner/login', home: '/partner/salon', email: accounts.owner},
  stylist: {login: '/stylist/login', home: '/stylist/availability', email: accounts.stylist},
} as const;

export async function signInAs(page: Page, role: keyof typeof roles) {
  const {login, home, email} = roles[role];
  await submitSignIn(page, login, email);
  await expect(page).toHaveURL(home);
}

export const adminSignInUrl = `${ADMIN_URL}/${ADMIN_ENTRY}`;

export async function signInAsAdmin(page: Page) {
  await submitSignIn(page, adminSignInUrl, accounts.admin, {otp: OTP});
  await expect(page).toHaveURL(`${ADMIN_URL}/dashboard/tenants`);
}

type Received = {method: string; path: string; body?: Record<string, unknown>};

/** The requests the mock backend has received, to prove that a refused action stopped in the frontend. */
export const backendRequests = async (page: Page): Promise<Received[]> => (await page.request.get(`${MOCK_URL}/__requests`)).json();
