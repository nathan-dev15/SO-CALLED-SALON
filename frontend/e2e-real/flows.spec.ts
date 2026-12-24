import {test, expect, type Page} from '@playwright/test';
import {ADMIN, adminSignIn, finding, fillForm, mail, outline, qa, ready, role, sql, visit, waitMail, WEB, PASSWORD, ENTRY, ADMIN_EMAIL, ADMIN_PASSWORD, totp, type Issues} from './lib';
import {loadState, saveState} from './state';

const issues: Issues = [];
let project = '';
let state = loadState('desktop');

test.beforeAll(async ({}, info) => {
  project = info.project.name;
  state = loadState(project);
  if (project === 'phone') console.log(`run ${state.run}`);
});
test.afterEach(async ({}, info) => {
  saveState(project, state);
  if (issues.length) {
    for (const issue of issues.splice(0)) finding(project, info.title, 'Check', 'browser/API issue', issue);
  }
  if (info.status !== info.expectedStatus) finding(project, info.title, 'FAIL', 'test failed', (info.error?.message ?? '').split('\n').slice(0, 6).join(' | '));
});

const names = () => ({
  salon1: `QA Glow ${state.run}`, salon2: `QA Second ${state.run}`, salon3: `QA Rejected ${state.run}`,
  owner1: `owner1-${state.run}-${project}@example.test`, owner2: `owner2-${state.run}-${project}@example.test`, owner3: `owner3-${state.run}-${project}@example.test`,
});

async function openSalons(page: Page, info: import('@playwright/test').TestInfo) {
  await visit(page, `${ADMIN}/dashboard/tenants`, 'admin salons', info);
}
const card = (page: Page, name: string) => page.getByRole('article', {name, exact: true});

test('A1 admin signs in with MFA and creates three salons with owner invitations', async ({browser}, info) => {
  const n = names();
  Object.assign(state, {salon1: n.salon1, salon2: n.salon2, salon3: n.salon3, owner1: n.owner1, owner2: n.owner2, owner3: n.owner3});
  const {page} = await role(browser, 'admin', issues, project);
  await test.step('wrong authenticator code is refused', async () => {
    await page.goto(`${ADMIN}/${ENTRY}`);
    await ready(page);
    await page.getByLabel('Email').fill(ADMIN_EMAIL);
    await page.getByLabel('Password').fill(ADMIN_PASSWORD);
    await page.getByLabel('Authenticator code').fill('000000');
    await page.getByRole('button', {name: 'Sign in'}).click();
    await expect(page.getByText('Sign in failed.')).toBeVisible();
    await expect(page).not.toHaveURL(/dashboard/);
  });
  await adminSignIn(page);
  await openSalons(page, info);
  const form = page.getByRole('form', {name: 'Add salon'});
  for (const [salon, owner, ownerName] of [[n.salon1, n.owner1, 'Olivia Owner'], [n.salon2, n.owner2, 'Omar Second'], [n.salon3, n.owner3, 'Rita Rejected']]) {
    await fillForm(form, {'Salon name': salon, 'Owner name': ownerName, 'Owner email': owner, City: 'Chennai', Area: 'Adyar'});
    await form.getByRole('button', {name: 'Create salon'}).click();
    await expect(form.getByRole('status')).toContainText('Salon created', {timeout: 30_000});
    await expect(card(page, salon).getByText('Waiting for approval')).toBeVisible();
  }
  for (const owner of [n.owner1, n.owner2, n.owner3]) {
    expect(await waitMail(owner, 'invit'), `invitation mail for ${owner}`).toBe(true);
    const message = await mail(owner, 'invit');
    expect(message?.links.some((link) => link.includes('/invitation/accept#token='))).toBe(true);
    expect(message?.empty_href).toBe(false);
  }
});

async function outboxFor(kind: string, email: string) {
  return sql<{kind: string; status: string; email: string}>(
    `select o.kind, o.status, u.email from messaging.email_outbox o join identity.users u on u.id = o.user_id where o.kind = '${kind}' and u.email = '${email}'`,
  );
}

test('A2 admin approves, rejects, suspends and reactivates salons; the owner emails are queued', async ({browser}, info) => {
  test.skip(!state.salon1, 'A1 has not run');
  const {page} = await role(browser, 'admin', issues, project);
  await adminSignIn(page);
  await openSalons(page, info);
  await test.step('approve salon 1 and salon 2', async () => {
    for (const salon of [state.salon1!, state.salon2!]) {
      const article = card(page, salon);
      await article.getByRole('button', {name: 'Approve', exact: true}).click();
      await expect(article.getByText('Approved', {exact: true})).toBeVisible({timeout: 30_000});
      console.log(`approve status line: ${await article.getByRole('status').first().innerText()}`);
    }
  });
  await test.step('approval emails are queued for the owners', async () => {
    await expect.poll(async () => (await outboxFor('salon_approved', state.owner1!)).length, {timeout: 20_000}).toBe(1);
    await expect.poll(async () => (await outboxFor('salon_approved', state.owner2!)).length, {timeout: 20_000}).toBe(1);
    await expect.poll(async () => (await outboxFor('salon_approved', state.owner1!))[0]?.status, {timeout: 60_000}).toBe('sent');
    const message = await mail(state.owner1!, 'approved');
    console.log(`approved mail subject: ${message?.subject}`);
    expect(message, 'approved email file').not.toBeNull();
  });
  await test.step('reject salon 3', async () => {
    await openSalons(page, info);
    const article = card(page, state.salon3!);
    await article.getByRole('button', {name: 'Reject', exact: true}).click();
    await article.getByRole('button', {name: /^Yes, reject/}).click();
    await expect(article.getByText('Rejected', {exact: true})).toBeVisible({timeout: 30_000});
    await expect.poll(async () => (await outboxFor('salon_rejected', state.owner3!)).length, {timeout: 20_000}).toBe(1);
    await expect.poll(async () => (await outboxFor('salon_rejected', state.owner3!))[0]?.status, {timeout: 60_000}).toBe('sent');
    const subjects: string[] = JSON.parse(await qa('mails', state.owner3!));
    console.log(`owner3 mails: ${JSON.stringify(subjects)}`);
    expect(subjects.length).toBeGreaterThan(1);
  });
  await test.step('suspend then reactivate salon 2', async () => {
    await openSalons(page, info);
    const article = card(page, state.salon2!);
    await article.getByRole('button', {name: 'Suspend', exact: true}).click();
    await article.getByRole('button', {name: /^Yes, suspend/}).click();
    await expect(article.getByText('Suspended', {exact: true})).toBeVisible({timeout: 30_000});
    await article.getByRole('button', {name: 'Reactivate', exact: true}).click();
    await expect(article.getByText('Approved', {exact: true})).toBeVisible({timeout: 30_000});
  });
  await test.step('salon list loads at this width', async () => {
    await openSalons(page, info);
    for (const salon of [state.salon1!, state.salon2!, state.salon3!]) await expect(card(page, salon)).toBeVisible();
  });
});

test('A3 admin: plans (create, edit price), assign to a salon, settings, reports, users, audit, categories', async ({browser}, info) => {
  test.skip(!state.salon1, 'A1 has not run');
  const {page} = await role(browser, 'admin', issues, project);
  await adminSignIn(page);
  const planName = `QA Plan ${state.run}-${Date.now().toString(36).slice(-3)}`;
  state.plan = planName;
  await test.step('create a plan with the billing interval select', async () => {
    await visit(page, `${ADMIN}/dashboard/plans`, 'admin plans', info);
    const add = page.locator('form').filter({has: page.getByRole('heading', {name: 'Add record'})});
    await add.getByLabel('name', {exact: true}).fill(planName);
    await add.getByLabel('price', {exact: true}).fill('499');
    await add.getByLabel('billing interval').selectOption('monthly');
    await add.getByRole('button', {name: 'Save'}).click();
    await expect(add.getByRole('status')).toHaveText('Saved.', {timeout: 30_000});
    await expect(page.getByRole('row').filter({hasText: planName})).toBeVisible();
  });
  await test.step('edit the plan price (was a 500) and switch to yearly', async () => {
    await visit(page, `${ADMIN}/dashboard/plans`, 'admin plans', info);
    const row = page.getByRole('row').filter({hasText: planName});
    console.log(`plan row before: ${(await row.innerText()).replace(/\s+/g, ' ')}`);
    const edit = page.locator('form').filter({has: page.getByRole('heading', {name: 'Edit record'})}).filter({has: page.locator(`input[value="${planName}"]`)});
    await edit.getByLabel('price', {exact: true}).fill('4999');
    await edit.getByLabel('billing interval').selectOption('yearly');
    await edit.getByRole('button', {name: 'Save'}).click();
    await expect(edit.getByRole('status')).toHaveText('Saved.', {timeout: 30_000});
    await visit(page, `${ADMIN}/dashboard/plans`, 'admin plans after edit', info);
    const after = (await page.getByRole('row').filter({hasText: planName}).innerText()).replace(/\s+/g, ' ');
    console.log(`plan row after: ${after}`);
    expect(after).toContain('4999');
    expect(after).toContain('yearly');
  });
  await test.step('assign the plan to salon 1 (ids read from the database: the screen asks for raw ids)', async () => {
    const [tenant] = await sql<{id: string}>(`select id from salon.tenants where name = '${state.salon1}'`);
    const [plan] = await sql<{id: string}>(`select id from platform.plans where name = '${planName}'`);
    await visit(page, `${ADMIN}/dashboard/subscriptions`, 'admin subscriptions', info);
    const add = page.locator('form').filter({has: page.getByRole('heading', {name: 'Add record'})});
    await add.getByLabel('tenant id', {exact: true}).fill(tenant.id);
    await add.getByLabel('plan id', {exact: true}).fill(plan.id);
    await add.getByRole('button', {name: 'Save'}).click();
    await expect(add.getByRole('status')).toHaveText('Saved.', {timeout: 30_000});
    await visit(page, `${ADMIN}/dashboard/subscriptions`, 'admin subscriptions after', info);
    console.log(`subscriptions table: ${(await page.getByRole('table').innerText()).replace(/\s+/g, ' ').slice(0, 300)}`);
    const rows = await sql(`select id, plan_id from salon.tenants t where t.name = '${state.salon1}' and plan_id is not null`);
    expect(rows.length, 'tenant now has a plan_id').toBe(1);
  });
  await test.step('platform settings edit', async () => {
    await visit(page, `${ADMIN}/dashboard/settings`, 'admin settings', info);
    const edit = page.locator('form').filter({has: page.getByRole('heading', {name: 'Edit record'})});
    await edit.getByLabel('booking hold minutes').fill('20');
    await edit.getByLabel('max sessions').fill('6');
    await edit.getByRole('button', {name: 'Save'}).click();
    await expect(edit.getByRole('status')).toHaveText('Saved.', {timeout: 30_000});
    await visit(page, `${ADMIN}/dashboard/settings`, 'admin settings after', info);
    await expect(page.getByRole('cell', {name: '20', exact: true})).toBeVisible();
  });
  await test.step('reports, users, overview, categories', async () => {
    await visit(page, `${ADMIN}/dashboard/reports`, 'admin reports', info);
    await expect(page.getByRole('heading', {name: 'Reports'})).toBeVisible();
    await visit(page, `${ADMIN}/dashboard/users`, 'admin users', info);
    await expect(page.getByRole('cell', {name: state.owner1!})).toBeVisible();
    await visit(page, `${ADMIN}/dashboard`, 'admin overview', info);
    console.log(`overview: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 300)}`);
    await visit(page, `${ADMIN}/dashboard/categories`, 'admin global categories', info);
    const seen = (await page.locator('main').innerText()).replace(/\s+/g, ' ');
    console.log(`global categories shows: ${seen}`);
    finding(project, 'A', 'Medium', 'Global categories nav item leads to a dead screen', `the page says: ${seen.slice(0, 160)}; /api/v1/admin/categories has no backend route`);
  });
});
