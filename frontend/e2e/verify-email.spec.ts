import type {Page} from '@playwright/test';
import {backendRequests, expect, hydrated, signInAs, submitSignIn, test} from './fixtures';
import {EXPIRED_LINK_TOKEN, LINK_TOKEN, accounts} from './test-data';

const VERIFY = '/api/v1/auth/email/verify';
// Only this spec's token: other specs run in parallel and call the same endpoint.
const verifyCalls = async (page: Page) => (await backendRequests(page)).filter((request) => request.path === VERIFY && request.body?.token === LINK_TOKEN);

test('a good link verifies the email and leaves the address bar clean', async ({page}) => {
  await page.goto(`/verify-email#token=${LINK_TOKEN}`);
  await hydrated(page);
  await expect(page.getByRole('button', {name: 'Verify email'})).toBeVisible();
  expect(page.url()).not.toContain(LINK_TOKEN);
  expect(await verifyCalls(page)).toHaveLength(0);
  await page.getByRole('button', {name: 'Verify email'}).click();
  await expect(page.getByText('Your email address is verified.')).toBeVisible();
  await page.getByRole('link', {name: 'Sign in'}).click();
  await expect(page).toHaveURL('/login');
  expect(await verifyCalls(page)).toHaveLength(1);
});

test('an expired link explains itself and offers a new email', async ({page}) => {
  await page.goto(`/verify-email#token=${EXPIRED_LINK_TOKEN}`);
  await hydrated(page);
  await page.getByRole('button', {name: 'Verify email'}).click();
  await expect(page.getByRole('alert').filter({hasText: 'invalid or has expired'})).toBeVisible();
  await page.getByRole('link', {name: 'Send a new verification email'}).click();
  await expect(page).toHaveURL('/verify-email/resend');
});

test('a page without a token is an invalid link and calls nothing', async ({page}) => {
  const countBefore = (await verifyCalls(page)).length;
  await page.goto('/verify-email');
  await expect(page.getByRole('alert').filter({hasText: 'invalid or has expired'})).toBeVisible();
  // Check that no new verify calls were made (the backend's received array is cumulative).
  expect(await verifyCalls(page)).toHaveLength(countBefore);
});

test('resend gives the same answer for any address and reports a limit', async ({page}) => {
  const answers: string[] = [];
  for (const email of ['customer@example.test', 'nobody@example.test']) {
    await page.goto('/verify-email/resend');
    await hydrated(page);
    await page.getByLabel('Email').fill(email);
    await page.getByRole('button', {name: 'Send verification email'}).click();
    const answer = page.getByRole('status').filter({hasText: 'If that address has an account'});
    await expect(answer).toBeVisible();
    answers.push(await answer.innerText());
  }
  expect(answers[0]).toBe(answers[1]);
  await page.goto('/verify-email/resend');
  await hydrated(page);
  await page.getByLabel('Email').fill('limited@example.test');
  await page.getByRole('button', {name: 'Send verification email'}).click();
  await expect(page.getByText('Too many attempts.')).toBeVisible();
  await expect(page.getByLabel('Email')).toHaveValue('limited@example.test');
});

test('the profile shows the email read only', async ({page}) => {
  await signInAs(page, 'customer');
  await page.goto('/account/profile');
  await hydrated(page);
  const email = page.getByLabel('Email');
  await expect(email).toHaveAttribute('readonly', '');
  await expect(page.getByText('Your email address cannot be changed.')).toBeVisible();
});

test('a refused cancellation explains the cutoff from the error code', async ({page}) => {
  await submitSignIn(page, '/login', accounts.fullCustomer);
  await expect(page).toHaveURL('/account');
  await page.goto('/account/appointments');
  await hydrated(page);
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', {name: 'Cancel'}).first().click();
  await expect(page.getByText('It is too late to cancel online. Please contact the salon.')).toBeVisible();
});
