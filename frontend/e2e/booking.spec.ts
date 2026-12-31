import type {Page} from '@playwright/test';
import {backendRequests, expect, hydrated, signInAs, submitSignIn, test} from './fixtures';
import {accounts} from './test-data';

const dates = (page: Page) => page.getByRole('group', {name: 'Date'}).getByRole('button');

test.beforeEach(async ({page}) => {
  await signInAs(page, 'customer');
  await page.goto('/book/e2e-studio');
  await hydrated(page);
  await page.getByLabel(/Haircut/).check();
});

test('a customer holds a slot and releases it', async ({page}) => {
  await dates(page).first().click();
  await page.getByRole('button', {name: 'Find available slots'}).click();
  await page.getByRole('radio').check();
  await page.getByRole('button', {name: 'Reserve temporarily'}).click();

  await expect(page.getByRole('heading', {name: '3. Review reservation'})).toBeVisible();
  await expect(page.getByText('Server-quoted total: ₹500')).toBeVisible();
  await expect(page.getByText(/Hold expires in \d+s/)).toBeVisible();
  await expect(page.getByRole('button', {name: 'Confirm appointment'})).toBeEnabled();

  await page.getByRole('button', {name: 'Release / restart'}).click();
  await expect(page.getByRole('heading', {name: '3. Review reservation'})).toHaveCount(0);
});

test('only the dates the salon offers can be chosen', async ({page}) => {
  await expect(dates(page)).toHaveCount(2);
  await expect(page.locator('input[type="date"]')).toHaveCount(0);
  await expect(page.getByText(/^More dates open on Monday /)).toBeVisible();
  await expect(page.getByRole('button', {name: 'Find available slots'})).toBeDisabled();
});

test.describe('rescheduling', () => {
  const rescheduleUrl = '/book/e2e-studio?reschedule=0f8fad5b-d9cb-469f-a165-70867728950e';

  test('opens preselected, labelled, and keeps reschedule_id in the requests', async ({page}) => {
    await page.context().clearCookies();
    await submitSignIn(page, '/login', accounts.fullCustomer);
    await expect(page).toHaveURL('/account');
    await page.goto(rescheduleUrl);
    await hydrated(page);

    await expect(page.getByRole('heading', {name: 'Rescheduling'})).toBeVisible();
    await expect(page.getByTestId('reschedule-panel')).toContainText('Test Stylist');
    await expect(page.getByTestId('reschedule-panel')).toContainText('Haircut');
    await expect(page.getByLabel(/Haircut/)).toBeChecked();
    await expect(page.getByLabel(/Stylist/)).toHaveValue('sty-1');

    await dates(page).first().click();
    await page.getByRole('button', {name: 'Find available slots'}).click();
    await page.getByRole('radio').check();
    await page.getByRole('button', {name: 'Reserve temporarily'}).click();
    await expect(page.getByText('New total: ₹500')).toBeVisible();

    const sent = (await backendRequests(page)).filter((request) => request.body?.reschedule_id);
    expect(sent.length).toBeGreaterThanOrEqual(2);
  });
});
