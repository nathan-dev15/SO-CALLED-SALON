import {expect, hydrated, test} from './fixtures';

test('a visitor searches from the home page and opens a salon and a stylist', async ({page}) => {
  await page.goto('/');
  await hydrated(page);
  await page.getByLabel('Service or salon').fill('Haircut');
  await page.getByRole('button', {name: 'Find salons'}).click();

  await expect(page).toHaveURL(/\/discover\?q=Haircut/);
  await expect(page.getByText('1 results')).toBeVisible();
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

test('a visitor who wants to book is sent to customer sign-in', async ({page}) => {
  await page.goto('/salons/e2e-studio');
  await page.getByRole('link', {name: 'Book appointment'}).click();
  await expect(page).toHaveURL('/login');
});
