import {execFile} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {resolve} from 'node:path';
import {promisify} from 'node:util';
import {expect, test, type Locator, type Page} from '@playwright/test';
import {hydrated} from '../e2e/fixtures';

const run = promisify(execFile);
const cacheWindowMs = 60_000;

function required(name: string) {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} for the disposable Sprint 3 stack.`);
  return value;
}

function localOrigin(name: string, fallback: string) {
  try {
    const url = new URL(process.env[name] ?? fallback);
    if (
      ['http:', 'https:'].includes(url.protocol) && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) &&
      url.pathname === '/' && !url.search && !url.hash && !url.username && !url.password
    ) return url.origin;
  } catch {
    // A malformed URL can contain credentials. Report the setting name only.
  }
  throw new Error(`${name} must be a loopback origin.`);
}

async function fixture(operation: string, ...args: string[]) {
  const python = process.env.S3_LIVE_PYTHON ?? 'python';
  try {
    const {stdout} = await run(python, [resolve(__dirname, 'fixtures.py'), operation, ...args], {timeout: 5_000});
    return stdout.trim();
  } catch {
    throw new Error(`The local ${operation} fixture failed. Check the Python environment and fixture setup.`);
  }
}

async function fill(form: Locator, values: Record<string, string>) {
  for (const [label, value] of Object.entries(values)) {
    await form.getByLabel(label, {exact: true}).fill(value);
  }
}

async function save(form: Locator) {
  await form.getByRole('button', {name: 'Save', exact: true}).click();
  await expect(form.getByRole('status')).toHaveText('Saved.');
}

async function adminSignIn(page: Page, origin: string) {
  const email = required('S3_LIVE_ADMIN_EMAIL');
  const password = required('S3_LIVE_ADMIN_PASSWORD');
  const entry = required('ADMIN_ENTRY_TOKEN');
  required('S3_LIVE_ADMIN_TOTP_URI');
  if (!/^[^\s@]+@example\.test$/.test(email)) throw new Error('Use a disposable @example.test admin account.');
  if (!/^[a-f0-9]{64}$/.test(entry)) throw new Error('Set ADMIN_ENTRY_TOKEN for the disposable stack.');
  try {
    await page.goto(`${origin}/${entry}`);
    await hydrated(page);
    const form = page.locator('main form');
    await fill(form, {Email: email, Password: password});
    const otp = await fixture('totp');
    if (!/^\d{6}$/.test(otp)) throw new Error('Expected a six-digit code.');
    await form.getByLabel('Authenticator code').fill(otp);
    await form.getByRole('button', {name: 'Sign in'}).click();
    await page.waitForURL(`${origin}/dashboard/tenants`, {timeout: 30_000});
  } catch {
    throw new Error('Local Super Admin sign-in failed. Check the fixture entry, credentials and authenticator clock.');
  }
}

async function acceptInvitation(page: Page, origin: string, email: string, password: string) {
  const directory = process.env.S3_LIVE_MAIL_DIR ?? resolve(__dirname, '../../backend/.mail');
  let invite = '';
  await expect.poll(async () => {
    invite = await fixture('invitation', directory, email);
    return Boolean(invite);
  }, {timeout: 45_000, intervals: [500, 1_000, 2_000], message: 'The owner invitation reached the local mail folder'}).toBe(true);

  try {
    const url = new URL(invite);
    if (url.origin !== origin || url.pathname !== '/invitation/accept' || url.search || url.username || url.password ||
      !/^#token=[A-Za-z0-9_-]{43}$/.test(url.hash)) throw new Error('Unexpected invitation link.');
    await page.goto(url.href);
    await fill(page.locator('main form'), {'New password': password, 'Repeat password': password});
    await page.getByRole('button', {name: 'Set password'}).click();
    await page.getByRole('link', {name: 'Salon owner sign in'}).click();
    await hydrated(page);
    await fill(page.locator('main form'), {Email: email, Password: password});
    await page.getByRole('button', {name: 'Sign in'}).click();
    await page.waitForURL(`${origin}/partner/salon`, {timeout: 30_000});
  } catch {
    throw new Error('Owner invitation acceptance or sign-in failed. Check the worker web URL and the local sign-in flow.');
  }
}

async function openDiscovery(page: Page, url: string) {
  await page.goto(url);
  await expect(page.getByRole('heading', {name: 'Discover salons'})).toBeVisible();
  await expect(page.getByText('Demo data only', {exact: false})).toHaveCount(0);
}

test('an invited owner sets up a salon and the approved listing becomes public', async ({page: admin, browser}) => {
  const web = localOrigin('S3_LIVE_WEB_URL', 'http://localhost:3000');
  const adminOrigin = localOrigin('S3_LIVE_ADMIN_URL', 'http://localhost:3001');
  if (web === adminOrigin) throw new Error('Use distinct local web and admin origins.');
  const id = randomUUID();
  const salonName = `Sprint 3 Salon ${id}`;
  const ownerEmail = `owner-${id}@example.test`;
  const ownerName = 'Sprint 3 Test Owner';
  const password = randomUUID();
  const stylistName = 'Sprint 3 Test Stylist';
  const serviceName = 'Sprint 3 Haircut';
  const address = '10 Example Street';
  const phone = '+1 (202) 555-0100';
  const discovery = `${web}/discover?${new URLSearchParams({q: salonName})}`;
  const ownerContext = await browser.newContext();
  const visitorContext = await browser.newContext();

  try {
    const owner = await ownerContext.newPage();
    const visitor = await visitorContext.newPage();
    const salon = admin.getByRole('article', {name: salonName, exact: true});

    await test.step('Create a pending salon in the Super Admin app', async () => {
      await adminSignIn(admin, adminOrigin);
      await admin.goto(`${adminOrigin}/dashboard/tenants`);
      await hydrated(admin);
      const form = admin.getByRole('form', {name: 'Add salon'});
      await fill(form, {'Salon name': salonName, 'Owner name': ownerName, 'Owner email': ownerEmail, City: 'Chennai', Area: 'Adyar'});
      await form.getByRole('button', {name: 'Create salon'}).click();
      await expect(form.getByRole('status')).toContainText('Salon created.');
      await expect(salon.getByText('Waiting for approval')).toBeVisible();
    });

    await test.step('Accept the delivered invitation and complete the branch and catalogue', async () => {
      await acceptInvitation(owner, web, ownerEmail, password);

      // The admin created the primary branch with city and area. The owner supplies its public contact details.
      await owner.goto(`${web}/partner/branches`);
      await hydrated(owner);
      const branch = owner.locator('form').filter({has: owner.getByRole('heading', {name: 'Edit record'})});
      await expect(branch.getByLabel('name', {exact: true})).toHaveValue(salonName);
      await fill(branch, {address, phone});
      await save(branch);
      const branchRow = owner.getByRole('row').filter({has: owner.getByRole('cell', {name: salonName, exact: true})});
      await expect(branchRow.getByRole('cell', {name: address, exact: true})).toBeVisible();
      await expect(branchRow.getByRole('cell', {name: phone, exact: true})).toBeVisible();

      await owner.goto(`${web}/partner/services`);
      await hydrated(owner);
      const service = owner.locator('form').filter({has: owner.getByRole('heading', {name: 'Add record'})});
      await fill(service, {name: serviceName, price: '500', 'duration minutes': '30'});
      await service.getByLabel('category').selectOption('Hair');
      await save(service);
      await expect(owner.getByRole('row').filter({hasText: serviceName})).toContainText('Hair');

      await owner.goto(`${web}/partner/stylists`);
      await hydrated(owner);
      const stylist = owner.locator('form').filter({has: owner.getByRole('heading', {name: 'Add record'})});
      // The approved owner-as-stylist flow activates immediately and assigns the primary branch.
      await fill(stylist, {name: stylistName, email: ownerEmail});
      await save(stylist);
      const stylistRow = owner.getByRole('row').filter({hasText: stylistName});
      await expect(stylistRow.getByRole('cell', {name: 'active', exact: true})).toBeVisible();
      await expect(stylistRow.getByRole('cell', {name: salonName, exact: true})).toBeVisible();
    });

    await test.step('Verify the completed pending salon stays private', async () => {
      // Prime the catalogue after setup, then read again once any previous response has expired.
      await openDiscovery(visitor, discovery);
      await expect(visitor.getByText(salonName, {exact: true})).toHaveCount(0);
      await new Promise<void>(done => setTimeout(done, cacheWindowMs + 1_000));
      await openDiscovery(visitor, discovery);
      await expect(visitor.getByText(salonName, {exact: true})).toHaveCount(0);
    });

    await test.step('Approve the salon and find its contact details, service and stylist as a visitor', async () => {
      await admin.reload();
      await hydrated(admin);
      await salon.getByRole('button', {name: 'Approve', exact: true}).click();
      await expect(salon.getByText('Salon approved.')).toBeVisible();

      const listing = visitor.getByRole('article').filter({has: visitor.getByText(salonName, {exact: true})});
      await expect.poll(async () => {
        await openDiscovery(visitor, discovery);
        return listing.count();
      }, {timeout: cacheWindowMs + 20_000, intervals: [1_000, 3_000, 5_000]}).toBe(1);
      await listing.getByRole('link', {name: 'View salon', exact: true}).click();
      await expect(visitor.getByRole('heading', {name: salonName, exact: true})).toBeVisible();
      await expect(visitor.getByText(address, {exact: true})).toBeVisible();
      const dialLink = visitor.getByRole('link', {name: phone, exact: true});
      await expect(dialLink).toBeVisible();
      await expect(dialLink).toHaveAttribute('href', 'tel:+12025550100');
      await expect(visitor.getByText(serviceName, {exact: true})).toBeVisible();
      await expect(visitor.getByRole('link', {name: stylistName})).toBeVisible();
    });
  } finally {
    await ownerContext.close();
    await visitorContext.close();
  }
});
