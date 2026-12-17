import {backendRequests, expect, hydrated, signInAs, submitSignIn, test} from './fixtures';
import {accounts} from './test-data';

/** Tomorrow's date in India, as the date input expects it. */
const tomorrow = () => new Date(Date.now() + (24 * 60 + 330) * 60_000).toISOString().slice(0, 10);

test.beforeEach(async ({page}) => {
  await signInAs(page, 'customer');
  await page.goto('/book/e2e-studio');
  await hydrated(page);
  await page.getByLabel(/Haircut/).check();
});

test('a customer holds a slot and releases it', async ({page}) => {
  await page.getByLabel('Date').fill(tomorrow());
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

test('a past date is refused without asking the backend', async ({page}) => {
  await page.getByLabel('Date').fill('2000-01-01');
  await page.getByRole('button', {name: 'Find available slots'}).click();

  await expect(page.getByText('Choose a valid date, today or later.')).toBeVisible();
  await expect(page.getByRole('radio')).toHaveCount(0);
  expect((await backendRequests(page)).filter((request) => request.body?.date === '2000-01-01')).toEqual([]);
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

    await page.getByLabel('Date').fill(tomorrow());
    await page.getByRole('button', {name: 'Find available slots'}).click();
    await page.getByRole('radio').check();
    await page.getByRole('button', {name: 'Reserve temporarily'}).click();
    await expect(page.getByText('New total: ₹500')).toBeVisible();

    const sent = (await backendRequests(page)).filter((request) => request.body?.reschedule_id);
    expect(sent.length).toBeGreaterThanOrEqual(2);
  });
});
