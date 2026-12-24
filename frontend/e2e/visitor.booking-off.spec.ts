import {expect, test} from './fixtures';

const hidden = 'a[href="/login"], a[href="/register"], a[href^="/book"]';

test('public pages offer no booking, sign-up or customer sign-in', async ({page}) => {
  for (const path of ['/', '/for-salons', '/discover', '/salons/e2e-studio', '/stylists/sty-1?salon=e2e-studio']) {
    await page.goto(path);
    await expect(page.getByRole('link', {name: 'For business'})).toBeVisible();
    await expect(page.locator(hidden), path).toHaveCount(0);
  }
});

test('booking, sign-up and customer sign-in addresses are not found', async ({page}) => {
  for (const path of ['/login', '/register', '/book/e2e-studio']) {
    expect((await page.goto(path))?.status(), path).toBe(404);
    // The title does not say what is hidden.
    expect(['SO-CALLED SALON', 'Page not found | SO-CALLED SALON'], path).toContain(await page.title());
  }
});

test('business sign-in stays', async ({page}) => {
  for (const path of ['/partner/login', '/stylist/login']) {
    await page.goto(path);
    await expect(page.getByRole('button', {name: 'Sign in'})).toBeVisible();
  }
});
