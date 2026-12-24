import {expect, hydrated, test} from './fixtures';
import {WEB_URL} from './test-data';

test('a visitor searches from the home page and opens a salon and a stylist', async ({page}) => {
  await page.goto('/');
  await hydrated(page);
  await page.getByLabel('Service or salon').fill('Haircut');
  await page.getByRole('button', {name: 'Find salons'}).click();

  await expect(page).toHaveURL(/\/discover\?q=Haircut/);
  await expect(page.getByText('1 result', {exact: true})).toBeVisible();
  await expect(page.getByText('Ivory Test Spa')).toHaveCount(0);

  await page.getByRole('link', {name: 'View salon'}).click();
  await expect(page.getByRole('heading', {name: 'Lime Test Studio'})).toBeVisible();
  await expect(page.getByText('₹500')).toBeVisible();

  await page.getByRole('link', {name: /Test Stylist/}).click();
  await expect(page.getByRole('heading', {name: 'Test Stylist'})).toBeVisible();
});

test('filtering by city shows only the salons there', async ({page}) => {
  await page.goto('/discover?city=Thanjavur');
  await expect(page.getByText('Ivory Test Spa')).toBeVisible();
  await expect(page.getByText('Lime Test Studio')).toHaveCount(0);
});

test('an unknown salon or stylist is a 404 page that leads back to discovery', async ({page}) => {
  for (const path of ['/salons/no-such-salon', '/stylists/no-such-stylist']) {
    expect((await page.goto(path))?.status(), path).toBe(404);
    await expect(page.getByRole('heading', {name: 'Page not found'})).toBeVisible();
    await expect(page.getByRole('banner').getByRole('link', {name: 'Discover'})).toBeVisible();
  }
  await page.getByRole('link', {name: 'Discover salons'}).click();
  await expect(page).toHaveURL('/discover');
});

test('a stylist address without a salon still opens the stylist', async ({page}) => {
  await page.goto('/stylists/sty-1');
  await expect(page.getByRole('heading', {name: 'Test Stylist'})).toBeVisible();
  await expect(page.getByRole('link', {name: '← Lime Test Studio'})).toBeVisible();
});

test('a visitor who wants to book is sent to customer sign-in', async ({page}) => {
  await page.goto('/salons/e2e-studio');
  await page.getByRole('link', {name: 'Book appointment'}).click();
  await expect(page).toHaveURL('/login');
});

test('a salon page can be shared on WhatsApp', async ({page}) => {
  await page.goto('/salons/e2e-studio');
  const share = page.getByRole('link', {name: /Share on WhatsApp/});
  const href = (await share.getAttribute('href')) ?? '';
  expect(href).toMatch(/^https:\/\/wa\.me\/\?text=/);
  // SITE_URL is the test server's address (playwright.config.ts), so the message carries the salon's page.
  expect(new URL(href).searchParams.get('text')).toBe(`Lime Test Studio, Adyar, Chennai on SO-CALLED SALON: ${WEB_URL}/salons/e2e-studio`);
  await expect(share).toHaveAttribute('target', '_blank');
  await expect(share).toHaveAttribute('rel', 'noopener noreferrer');
});
