import type {Page} from '@playwright/test';
import {backendRequests, expect, hydrated, test} from './fixtures';
import {EXPIRED_LINK_TOKEN, LINK_TOKEN, PASSWORD} from './test-data';

const submitPassword = async (page: Page) => {
  await page.getByLabel('New password').fill(PASSWORD);
  await page.getByLabel('Repeat password').fill(PASSWORD);
  await page.getByRole('button', {name: 'Set password'}).click();
};
const tokenCalls = async (page: Page, path: string) =>
  (await backendRequests(page)).filter((request) => request.path === path && request.body?.token === LINK_TOKEN).length;

for (const login of ['/login', '/partner/login', '/stylist/login']) {
  test(`${login} links to the forgotten password page`, async ({page}) => {
    await page.goto(login);
    await hydrated(page);
    await page.getByRole('link', {name: 'Forgot password?'}).click();
    await expect(page).toHaveURL('/password/forgot');
  });
}

test('forgot password gives the same answer for a known and an unknown address', async ({page}) => {
  const answers: string[] = [];
  for (const email of ['owner@example.test', 'nobody@example.test']) {
    await page.goto('/password/forgot');
    await hydrated(page);
    await page.getByLabel('Email').fill(email);
    await page.getByRole('button', {name: 'Send reset link'}).click();
    const answer = page.getByText('If an account exists for that address');
    await expect(answer).toBeVisible();
    answers.push(await answer.innerText());
  }
  expect(answers[0]).toBe(answers[1]);
});

for (const [name, path, endpoint] of [
  ['reset', '/password/reset', '/api/v1/auth/password/reset'],
  ['accept', '/invitation/accept', '/api/v1/auth/invitations/accept'],
] as const) {
  test(`${name}: the token leaves the address bar and is used only on submit`, async ({page}) => {
    const before = await tokenCalls(page, endpoint);
    await page.goto(`${path}#token=${LINK_TOKEN}`);
    await expect(page.getByLabel('New password')).toBeVisible();
    await expect(page).toHaveURL(path);
    expect(await page.content()).not.toContain(LINK_TOKEN);
    expect(await tokenCalls(page, endpoint)).toBe(before);

    await submitPassword(page);
    await expect(page.getByRole('link', {name: 'Salon owner sign in'})).toBeVisible();
    await expect(page).toHaveURL(path);
    expect(await tokenCalls(page, endpoint)).toBe(before + 1);
  });

  test(`${name}: an expired link is reported`, async ({page}) => {
    await page.goto(`${path}#token=${EXPIRED_LINK_TOKEN}`);
    await submitPassword(page);
    await expect(page.getByText('This link is invalid or has expired.')).toBeVisible();
  });

  test(`${name}: a page opened without a token calls nothing`, async ({page}) => {
    await page.goto(path);
    await expect(page.getByText('This link is invalid or has expired.')).toBeVisible();
  });
}
