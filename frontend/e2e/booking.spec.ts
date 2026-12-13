import {backendRequests, expect, hydrated, signInAs, test} from './fixtures';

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
