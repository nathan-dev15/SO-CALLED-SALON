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
  await expect(salon.getByText('Salon is active.')).toBeVisible();
  await salon.getByRole('button', {name: 'Withdraw approval'}).click();
  await salon.getByRole('button', {name: 'Cancel'}).click();
  await expect(salon.getByText('Approved', {exact: true})).toBeVisible();
  await salon.getByRole('button', {name: 'Withdraw approval'}).click();
  await salon.getByRole('button', {name: 'Yes, withdraw'}).click();
  await expect(salon).toContainText('Waiting for approval');

  await salon.getByText('Edit details').click();
  const change = salon.getByRole('form', {name: `Change owner email for ${name}`});
  const ownerEmail = change.getByLabel('Owner email');
  await ownerEmail.fill('admin@example.test');
  await change.getByRole('button', {name: 'Change email'}).click();
  await expect(change.getByRole('status')).toHaveText('This email address cannot be used for a salon owner.');
  await expect(ownerEmail).toHaveValue('admin@example.test');
  await expect(salon.getByText(`Test Owner (${values['Owner email']})`, {exact: true})).toBeVisible();

  const correctedEmail = `changed-${id}@example.test`;
  await ownerEmail.fill(correctedEmail);
  await change.getByRole('button', {name: 'Change email'}).click();
  await expect(change.getByRole('status')).toHaveText('Owner email saved.');
  await expect(salon.getByText(`Test Owner (${correctedEmail})`, {exact: true})).toBeVisible();
  values['Owner email'] = correctedEmail;

  // The same owner email again: the values stay in the form.
  for (const [label, value] of Object.entries(values)) await add.getByLabel(label).fill(value);
  await add.getByRole('button', {name: 'Create salon'}).click();
  await expect(add.getByRole('status')).toHaveText('This owner email is already registered.');
  await expect(add.getByLabel('Salon name')).toHaveValue(name);
});
