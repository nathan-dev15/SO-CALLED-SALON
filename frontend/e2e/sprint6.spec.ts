import {expect, hydrated, signInAs, signInAsAdmin, test} from './fixtures';
import {ADMIN_URL, WEB_URL} from './test-data';

async function addSalon(page: import('@playwright/test').Page, name: string, email: string) {
  await page.goto(`${ADMIN_URL}/dashboard/tenants`);
  await hydrated(page);
  const add = page.getByRole('form', {name: 'Add salon'});
  const values = {'Salon name': name, 'Owner name': 'Test Owner', 'Owner email': email, City: 'Chennai', Area: 'Adyar'};
  for (const [label, value] of Object.entries(values)) await add.getByLabel(label).fill(value);
  await add.getByRole('button', {name: 'Create salon'}).click();
  await expect(add.getByRole('status')).toContainText('Salon created.');
  return page.getByRole('article', {name});
}

test('the Super Admin rejects a pending salon, and suspends and reactivates an approved one', async ({page}) => {
  const id = Date.now();
  await signInAsAdmin(page);

  const rejected = await addSalon(page, `Reject Test ${id}`, `reject-${id}@example.test`);
  await rejected.getByRole('button', {name: 'Reject'}).click();
  await rejected.getByRole('button', {name: 'Yes, reject'}).click();
  await expect(rejected.getByText('Salon rejected.')).toBeVisible();

  const salon = await addSalon(page, `Suspend Test ${id}`, `suspend-${id}@example.test`);
  await salon.getByRole('button', {name: 'Approve'}).click();
  await expect(salon.getByText('Salon is active.')).toBeVisible();
  await salon.getByRole('button', {name: 'Suspend'}).click();
  await salon.getByRole('button', {name: 'Yes, suspend'}).click();
  await expect(salon.getByText('Salon suspended.')).toBeVisible();
  await page.reload();
  await hydrated(page);
  await expect(page.getByRole('article', {name: `Suspend Test ${id}`})).toContainText('Suspended');
  await page.getByRole('article', {name: `Suspend Test ${id}`}).getByRole('button', {name: 'Reactivate'}).click();
  await expect(page.getByText('Salon is active.')).toBeVisible();
});

test('the Super Admin changes the platform settings and sees the report totals', async ({page}) => {
  await signInAsAdmin(page);
  await page.goto(`${ADMIN_URL}/dashboard/settings`);
  await hydrated(page);
  const edit = page.locator('form').filter({hasText: 'Edit record'});
  await edit.getByLabel('booking hold minutes').fill('15');
  await edit.getByRole('button', {name: 'Save'}).click();
  await expect(edit.getByRole('status')).toHaveText('Saved.');
  await expect(page.getByRole('button', {name: 'Add record'})).toHaveCount(0);

  await edit.getByLabel('max sessions').fill('0');
  await edit.getByRole('button', {name: 'Save'}).click();
  await expect(edit.getByRole('status')).toHaveText('Invalid number.');

  await page.goto(`${ADMIN_URL}/dashboard/reports`);
  await expect(page.getByText('Revenue (30 days)')).toBeVisible();
  await expect(page.getByText('1500.75')).toBeVisible();
});

test('the Super Admin assigns a plan to a salon', async ({page}) => {
  await signInAsAdmin(page);
  await page.goto(`${ADMIN_URL}/dashboard/subscriptions`);
  await hydrated(page);
  const add = page.locator('form').filter({hasText: 'Add record'});
  await add.getByLabel('tenant id').fill('not-a-uuid');
  await add.getByLabel('plan id').fill('not-a-uuid');
  await add.getByRole('button', {name: 'Save'}).click();
  await expect(add.getByRole('status')).toHaveText('Invalid identifier.');
  await add.getByLabel('tenant id').fill('3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a');
  await add.getByLabel('plan id').fill('4a2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3b');
  await add.getByRole('button', {name: 'Save'}).click();
  await expect(add.getByRole('status')).toHaveText('Saved.');
});

test('the salon owner sees the subscription of the salon', async ({page}) => {
  await signInAs(page, 'owner');
  await page.goto(`${WEB_URL}/partner/subscriptions`);
  await expect(page.getByRole('heading', {name: 'Subscription'})).toBeVisible();
  await expect(page.getByText('Starter').first()).toBeVisible();
  await expect(page.getByText('999.00').first()).toBeVisible();
});
