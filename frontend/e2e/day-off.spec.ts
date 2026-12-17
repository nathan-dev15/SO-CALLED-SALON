import type {Page} from '@playwright/test';
import {backendRequests, expect, hydrated, signInAs, submitSignIn, test} from './fixtures';
import {accounts} from './test-data';

/** A date `days` ahead in India time, the way the screens count "today". */
const ahead = (days: number) => new Date(Date.now() + 5.5 * 3600_000 + days * 86400_000).toISOString().slice(0, 10);

/** The error message rendered by DayOffManager. Excludes the Next.js route announcer which also carries role="alert". */
const errorAlert = (page: Page) => page.locator('[role="alert"]:not(#__next-route-announcer__)');

async function add(page: Page, date: string, note = '') {
  await page.getByLabel('Date').fill(date);
  await page.getByLabel('Note (optional)').fill(note);
  await page.getByRole('button', {name: 'Add day off'}).click();
}

test.describe('stylist day off', () => {
  test.beforeEach(async ({page}) => {
    await signInAs(page, 'stylist');
    await page.goto('/stylist/day-off');
    await hydrated(page);
  });

  test('add, list and remove a day off', async ({page}) => {
    await expect(page.getByText('No days off scheduled.')).toBeVisible();
    await page.getByRole('navigation').getByRole('link', {name: 'Day off', exact: true}).waitFor();

    const date = ahead(12);
    await add(page, date, 'Family function');
    await expect(page.getByText('Day off added.')).toBeVisible();
    const list = page.getByRole('list', {name: 'Scheduled days off'});
    await expect(list.getByText('Family function')).toBeVisible();
    await expect(page.getByLabel('Date')).toHaveValue('');
    expect((await backendRequests(page)).some((r) => r.method === 'POST' && r.path === '/api/v1/stylist/day-off' && r.body?.date === date)).toBe(true);

    await list.getByRole('button', {name: /^Remove day off on/}).click();
    await expect(page.getByText('Day off removed.')).toBeVisible();
    await expect(page.getByText('No days off scheduled.')).toBeVisible();
  });

  test('explains when the day has upcoming bookings and keeps the date', async ({page}) => {
    const date = ahead(13);
    await add(page, date, 'Has bookings');
    await expect(errorAlert(page)).toContainText('This day has 2 upcoming bookings, so it cannot be a day off. Ask the salon owner to cancel or move them');
    await expect(page.getByLabel('Date')).toHaveValue(date);
    await expect(page.getByText('No days off scheduled.')).toBeVisible();
  });

  test('a second day off on the same date is refused', async ({page}) => {
    const date = ahead(14);
    await add(page, date);
    await expect(page.getByText('Day off added.')).toBeVisible();
    await add(page, date);
    await expect(errorAlert(page)).toHaveText('A day off is already saved for this date.');
  });

  test('a past date never reaches the backend', async ({page}) => {
    const before = (await backendRequests(page)).length;
    // The browser limits the picker, but the server action checks again.
    await page.getByLabel('Date').evaluate((input: HTMLInputElement) => input.removeAttribute('min'));
    await add(page, ahead(-3));
    await expect(errorAlert(page)).toHaveText('Choose today or a later date.');
    expect((await backendRequests(page)).filter((r) => r.method === 'POST')).toHaveLength(
      (await backendRequests(page)).slice(0, before).filter((r) => r.method === 'POST').length,
    );
  });
});

test.describe('owner view of stylist day off', () => {
  test.beforeEach(async ({page}) => {
    await submitSignIn(page, '/partner/login', accounts.fullOwner);
    await expect(page).toHaveURL('/partner/salon');
    await page.goto('/partner/stylist-day-off');
    await hydrated(page);
  });

  test('shows one stylist at a time and adds a day off for them', async ({page}) => {
    const choose = page.getByRole('navigation', {name: 'Choose a stylist'});
    await expect(choose.getByRole('link')).toHaveCount(2);
    await choose.getByRole('link', {name: 'Test Stylist'}).click();
    await expect(page).toHaveURL(/stylist=19cbbb32-8f1a-4c9c-83fe-ded1c88f0012/);
    await expect(page.getByRole('heading', {level: 2, name: 'Test Stylist'})).toBeVisible();
    await hydrated(page);

    await add(page, ahead(15), 'Training');
    await expect(page.getByText('Day off added.')).toBeVisible();
    await expect(page.getByRole('list', {name: 'Scheduled days off'}).getByText('Training')).toBeVisible();
    const sent = await backendRequests(page);
    expect(sent.some((r) => r.method === 'POST' && r.path === '/api/v1/partner/stylists/19cbbb32-8f1a-4c9c-83fe-ded1c88f0012/day-off')).toBe(true);
  });

  test('tells the owner to cancel or move the bookings', async ({page}) => {
    await add(page, ahead(16), 'Has bookings');
    await expect(errorAlert(page)).toContainText('Cancel or move them first');
  });
});
