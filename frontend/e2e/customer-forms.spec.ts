import {expect, hydrated, signInAs, test} from './fixtures';
import {accounts} from './test-data';
import type {Page} from '@playwright/test';

// The mock backend answers 503 to a profile or registration request with this name.
const typed = {Name: 'Fail Test', Email: 'retry@example.test', Phone: '9000000000'};

async function fill(page: Page) {
  for (const [label, value] of Object.entries(typed)) await page.getByLabel(label).fill(value);
}

async function expectKept(page: Page, values: Record<string, string> = typed) {
  // The exact reply: the dev server's own indicator also has the status role.
  await expect(page.getByText('Request could not be completed.')).toBeVisible();
  for (const [label, value] of Object.entries(values)) await expect(page.getByLabel(label)).toHaveValue(value);
}

test('a failed profile save keeps the typed values', async ({page}) => {
  await signInAs(page, 'customer');
  await page.goto('/account/profile');
  await hydrated(page);
  // The email is read only (D-018 rule 10), so only the other fields are typed.
  for (const [label, value] of Object.entries(typed)) if (label !== 'Email') await page.getByLabel(label).fill(value);
  await page.getByRole('button', {name: 'Save profile'}).click();
  await expectKept(page, {...typed, Email: accounts.customer});
});

test('a failed registration keeps the typed values and clears the password', async ({page}) => {
  await page.goto('/register');
  await hydrated(page);
  await fill(page);
  await page.getByLabel('Password').fill('e2e-password-only');
  await page.getByRole('button', {name: 'Register'}).click();
  await expectKept(page);
  await expect(page.getByLabel('Password')).toHaveValue('');
});
