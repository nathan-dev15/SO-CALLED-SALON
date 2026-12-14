import {expect, hydrated, signInAsAdmin, test} from './fixtures';
import {ADMIN_URL} from './test-data';

test('the Super Admin creates a salon, then approves it and withdraws the approval', async ({page}) => {
  const id = Date.now();
  const name = `Exit Test Salon ${id}`;
  await signInAsAdmin(page);
  await page.goto(`${ADMIN_URL}/dashboard/tenants`);
  await hydrated(page);

  const add = page.getByRole('form', {name: 'Add salon'});
  const values = {'Salon name': name, 'Owner name': 'Test Owner', 'Owner email': `owner-${id}@example.test`, City: 'Chennai', Area: 'Adyar'};
  for (const [label, value] of Object.entries(values)) await add.getByLabel(label).fill(value);
  await add.getByRole('button', {name: 'Create salon'}).click();
  await expect(add.getByRole('status')).toContainText('Salon created.');

  const salon = page.getByRole('article', {name});
  await expect(salon).toContainText('Waiting for approval');
  await salon.getByRole('button', {name: 'Resend invitation'}).click();
  await expect(salon.getByText('A new invitation is on its way to the owner.')).toBeVisible();
  await salon.getByRole('button', {name: 'Approve'}).click();
  await expect(salon.getByText('Salon approved.')).toBeVisible();
  await salon.getByRole('button', {name: 'Withdraw approval'}).click();
  await expect(salon).toContainText('Waiting for approval');

  // The same owner email again: the values stay in the form.
  for (const [label, value] of Object.entries(values)) await add.getByLabel(label).fill(value);
  await add.getByRole('button', {name: 'Create salon'}).click();
  await expect(add.getByRole('status')).toHaveText('This salon or owner email is already registered.');
  await expect(add.getByLabel('Salon name')).toHaveValue(name);
});
