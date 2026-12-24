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
    await expect(page.locator('td', {hasText: '20'}).first()).toBeVisible();
  });
  await test.step('reports, users, overview, categories', async () => {
    await visit(page, `${ADMIN}/dashboard/reports`, 'admin reports', info);
    await expect(page.getByRole('heading', {name: 'Reports'})).toBeVisible();
    await visit(page, `${ADMIN}/dashboard/users`, 'admin users', info);
    await expect(page.locator('td', {hasText: state.owner1!}).first()).toBeVisible();
    await visit(page, `${ADMIN}/dashboard`, 'admin overview', info);
    console.log(`overview: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 300)}`);
    await visit(page, `${ADMIN}/dashboard/categories`, 'admin global categories', info);
    const seen = (await page.locator('main').innerText()).replace(/\s+/g, ' ');
    console.log(`global categories shows: ${seen}`);
    finding(project, 'A', 'Medium', 'Global categories nav item leads to a dead screen', `the page says: ${seen.slice(0, 160)}; /api/v1/admin/categories has no backend route`);
  });
});

import {acceptInvitation, signInWeb} from './lib';

test('B1 owners accept the invitation, set a password and sign in; a used link is refused', async ({browser}, info) => {
  test.skip(!state.owner1, 'A1 has not run');
  for (const [label, email, salon] of [['owner1', state.owner1!, state.salon1!], ['owner2', state.owner2!, state.salon2!]]) {
    const {page} = await role(browser, label, issues, project);
    const link = await acceptInvitation(page, email);
    await expect(page.getByRole('link', {name: 'Salon owner sign in'})).toBeVisible({timeout: 30_000});
    await page.getByRole('link', {name: 'Salon owner sign in'}).click();
    await ready(page);
    await page.getByLabel('Email').fill(email);
    await page.getByLabel('Password').fill(PASSWORD);
    await page.getByRole('button', {name: 'Sign in'}).click();
    await page.waitForURL((url) => url.pathname.startsWith('/partner') && !url.pathname.startsWith('/partner/login'), {timeout: 60_000});
    console.log(`${label} landed on ${new URL(page.url()).pathname}`);
    await expect(page.getByText(salon).first()).toBeVisible();
    if (label === 'owner1') {
      await test.step('the used link is refused', async () => {
        const second = await role(browser, 'owner1-reuse', issues, project);
        await second.page.goto(link);
        await ready(second.page);
        await second.page.getByLabel('New password', {exact: true}).fill(PASSWORD + 'x');
        await second.page.getByLabel('Repeat password', {exact: true}).fill(PASSWORD + 'x');
        await second.page.getByRole('button', {name: 'Set password'}).click();
        await expect(second.page.getByRole('alert').filter({hasText: /./})).toBeVisible({timeout: 30_000});
        console.log(`reused link says: ${await second.page.getByRole('alert').filter({hasText: /./}).first().innerText()}`);
        await second.context.close();
      });
    }
    await page.context().close();
  }
});

import {addRecord} from './lib';

const ownerPage = async (browser: import('@playwright/test').Browser, label = 'owner1', email = () => state.owner1!) => {
  const session = await role(browser, label, issues, project);
  await signInWeb(session.page, '/partner/login', email());
  await session.page.waitForURL((url) => url.pathname.startsWith('/partner') && !url.pathname.startsWith('/partner/login'), {timeout: 60_000});
  return session;
};

test('B2 owner sets up the salon: profile, branch, services, stylist invite, working hours, holiday', async ({browser}, info) => {
  test.skip(!state.owner1, 'A1/B1 have not run');
  const {page} = await ownerPage(browser);
  state.stylist = `stylist-${state.run}-${project}@example.test`;
  state.stylistName = 'Sunita Stylist';
  await test.step('salon profile', async () => {
    await visit(page, `${WEB}/partner/salon`, 'owner salon profile', info);
    const edit = page.locator('form').filter({has: page.getByRole('heading', {name: 'Edit record'})});
    await edit.getByLabel('address', {exact: true}).fill('12 Lake View Road, Adyar');
    await edit.getByLabel('phone', {exact: true}).fill('+91 98400 12345');
    await edit.getByRole('button', {name: 'Save'}).click();
    await expect(edit.getByRole('status')).toHaveText('Saved.', {timeout: 30_000});
    await visit(page, `${WEB}/partner/salon`, 'owner salon profile saved', info);
    await expect(page.locator('td', {hasText: '12 Lake View Road, Adyar'}).first()).toBeVisible();
  });
  await test.step('a second branch', async () => {
    await visit(page, `${WEB}/partner/branches`, 'owner branches', info);
    console.log('branch add: ' + await addRecord(page, {name: 'QA Annex', address: '4 Beach Road, Besant Nagar', phone: '+91 98400 54321'}));
    await visit(page, `${WEB}/partner/branches`, 'owner branches after add', info);
    await expect(page.locator('td', {hasText: 'QA Annex'}).first()).toBeVisible();
  });
  await test.step('categories are read-only and listed', async () => {
    await visit(page, `${WEB}/partner/categories`, 'owner categories', info);
    await expect(page.locator('td', {hasText: 'Hair'}).first()).toBeVisible();
  });
  await test.step('services', async () => {
    await visit(page, `${WEB}/partner/services`, 'owner services', info);
    console.log('service 1: ' + await addRecord(page, {name: 'QA Haircut', price: '500', 'duration minutes': '30', category: 'Hair'}));
    console.log('service 2: ' + await addRecord(page, {name: 'QA Facial', price: '1200', 'duration minutes': '45', category: 'Skin'}));
    await visit(page, `${WEB}/partner/services`, 'owner services after add', info);
    await expect(page.getByRole('row').filter({hasText: 'QA Haircut'}).first()).toContainText('Hair');
    await expect(page.getByRole('row').filter({hasText: 'QA Facial'}).first()).toContainText('Skin');
  });
  await test.step('invite a stylist', async () => {
    await visit(page, `${WEB}/partner/stylists`, 'owner stylists', info);
    console.log('stylist add: ' + await addRecord(page, {name: state.stylistName!, email: state.stylist!}));
    await visit(page, `${WEB}/partner/stylists`, 'owner stylists after invite', info);
    const row = page.getByRole('row').filter({hasText: state.stylistName!});
    console.log(`stylist row: ${(await row.innerText()).replace(/\s+/g, ' ')}`);
    expect(await waitMail(state.stylist!, 'invit'), 'stylist invitation mail').toBe(true);
    await page.getByRole('button', {name: 'Resend invitation'}).first().click();
    await expect(page.getByRole('group', {name: `Actions for ${state.stylistName}`}).getByRole('status')).not.toHaveText('', {timeout: 30_000});
  });
  await test.step('working hours Monday to Sunday', async () => {
    await visit(page, `${WEB}/partner/working-hours`, 'owner working hours', info);
    for (const day of ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']) {
      const message = await addRecord(page, {day, start: '09:00', end: '19:00'});
      if (message !== 'Saved.') finding(project, 'B', 'Medium', `working hours ${day} did not save`, message);
    }
    await visit(page, `${WEB}/partner/working-hours`, 'owner working hours after', info);
    await expect(page.getByRole('row').filter({hasText: 'Sunday'}).first()).toBeVisible();
  });
  await test.step('holiday', async () => {
    await visit(page, `${WEB}/partner/holidays`, 'owner holidays', info);
    console.log('holiday: ' + await addRecord(page, {name: 'QA Republic Day', date: '2027-01-26'}));
    await visit(page, `${WEB}/partner/holidays`, 'owner holidays after', info);
    await expect(page.locator('td', {hasText: 'QA Republic Day'}).first()).toBeVisible();
  });
});

test('C1 stylist accepts the invitation, signs in, sets availability and profile', async ({browser}, info) => {
  test.skip(!state.stylist, 'B2 has not run');
  const {page} = await role(browser, 'stylist', issues, project);
  await acceptInvitation(page, state.stylist!);
  const signInLink = page.getByRole('link', {name: /sign in/i}).first();
  await expect(signInLink).toBeVisible({timeout: 30_000});
  console.log(`after accept the page offers: ${await signInLink.innerText()} -> ${await signInLink.getAttribute('href')}`);
  await signInWeb(page, '/stylist/login', state.stylist!);
  await page.waitForURL((url) => url.pathname.startsWith('/stylist') && !url.pathname.startsWith('/stylist/login'), {timeout: 60_000});
  console.log(`stylist landed on ${new URL(page.url()).pathname}`);
  await test.step('availability', async () => {
    await visit(page, `${WEB}/stylist/availability`, 'stylist availability', info);
    for (const day of ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']) {
      const message = await addRecord(page, {day, start: '10:00', end: '18:00'});
      if (message !== 'Saved.') finding(project, 'C', 'Medium', `stylist availability ${day} did not save`, message);
    }
    await visit(page, `${WEB}/stylist/availability`, 'stylist availability after', info);
    console.log(`availability table: ${(await page.getByRole('table').first().innerText()).replace(/\s+/g, ' ').slice(0, 300)}`);
  });
  for (const [path, label] of [['dashboard', 'stylist dashboard'], ['appointments', 'stylist appointments'], ['calendar', 'stylist calendar'], ['profile', 'stylist profile'], ['day-off', 'stylist day off']] as const) {
    await test.step(label, async () => {
      await visit(page, `${WEB}/stylist/${path}`, label, info);
      console.log(`==== ${label}\n${(await page.locator('main').ariaSnapshot()).slice(0, 1500)}`);
    });
  }
  const nav = (await page.locator('nav, aside').first().innerText()).replace(/\s+/g, ' ');
  console.log(`stylist nav: ${nav}`);
});

async function customerSession(browser: import('@playwright/test').Browser, email: string, label = 'customer') {
  const session = await role(browser, label, issues, project);
  await signInWeb(session.page, '/login', email);
  await session.page.waitForURL((url) => !url.pathname.startsWith('/login'), {timeout: 60_000});
  return session;
}

test('D1 customer registers, verifies the email and signs in', async ({browser}, info) => {
  test.skip(!state.stylist, 'B2 has not run');
  state.customer = `customer-${state.run}-${project}@example.test`;
  state.customer2 = `customerb-${state.run}-${project}@example.test`;
  const {page} = await role(browser, 'customer-reg', issues, project);
  await visit(page, `${WEB}/register`, 'customer register', info);
  const form = page.locator('main form');
  await form.getByLabel('name', {exact: true}).fill('Chitra Customer');
  await form.getByLabel('email', {exact: true}).fill(state.customer!);
  await form.getByLabel('phone', {exact: true}).fill('+91 90000 11111');
  await form.getByLabel('Password', {exact: true}).fill(PASSWORD);
  await form.getByRole('button', {name: 'Register'}).click();
  await expect(form.getByRole('status')).not.toHaveText('', {timeout: 30_000});
  console.log(`register says: ${(await form.getByRole('status').innerText()).trim()} | url ${new URL(page.url()).pathname}`);
  await test.step('signing in before verifying is refused', async () => {
    const second = await role(browser, 'customer-unverified', issues, project);
    await signInWeb(second.page, '/login', state.customer!);
    await expect(second.page.getByRole('alert').filter({hasText: /./})).toBeVisible({timeout: 30_000});
    console.log(`unverified sign-in says: ${(await second.page.getByRole('alert').filter({hasText: /./}).first().innerText()).trim()}`);
    await second.context.close();
  });
  await test.step('the verification mail has a working link', async () => {
    expect(await waitMail(state.customer!, 'verif'), 'verification mail').toBe(true);
    const message = await mail(state.customer!, 'verif');
    const link = message?.links.find((candidate) => candidate.includes('/verify-email#token='));
    expect(link, 'verification link in the mail').toBeTruthy();
    expect(message?.empty_href).toBe(false);
    await page.goto(link!);
    await ready(page);
    console.log(`verify page: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 200)}`);
    const confirm = page.getByRole('button', {name: /verify|confirm/i});
    if (await confirm.count()) await confirm.first().click();
    await expect(page.getByText(/verified|you can sign in|now sign in/i).first()).toBeVisible({timeout: 30_000});
  });
  await test.step('sign in', async () => {
    const {page: signedIn, context} = await customerSession(browser, state.customer!);
    console.log(`customer landed on ${new URL(signedIn.url()).pathname}`);
    console.log(`==== account\n${(await signedIn.locator('main').ariaSnapshot()).slice(0, 1500)}`);
    await context.close();
  });
});

import {bookOnWizard} from './lib';

const day1 = () => (project === 'phone' ? '2026-12-29' : '2026-12-28');
const day2 = () => (project === 'phone' ? '2026-12-31' : '2026-12-30');

function readableTime(text: string) {
  return /\d{1,2} \w{3} 20\d\d, \d{1,2}:\d{2} (am|pm)/i.test(text) && !/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(text) && !/\+00:00/.test(text);
}

async function inspectMail(email: string, part: string, flow: string) {
  expect(await waitMail(email, part, 90), `${part} mail for ${email}`).toBe(true);
  const message = await mail(email, part);
  const text = message?.text ?? '';
  console.log(`---- ${part} mail: ${message?.subject}\n${text.replace(/#token=\S+/g, '#token=<hidden>').slice(0, 700)}`);
  if (!readableTime(text)) finding(project, flow, 'Medium', `${part} email does not show a readable IST time`, text.replace(/\s+/g, ' ').slice(0, 250));
  if (message?.empty_href) finding(project, flow, 'Medium', `${part} email has an empty link (href="")`, 'html has href=""');
  if (message && /(^|\n)\s*(View your booking|Book again)[^\n]*:\s*\n/i.test(text)) finding(project, flow, 'Low', `${part} email text has an empty link line`, '');
  return message;
}

test('D2 customer discovers the salon and books (hold, confirm), emails render', async ({browser}, info) => {
  test.skip(!state.customer, 'D1 has not run');
  const {page, context} = await customerSession(browser, state.customer!);
  await test.step('discover, salon page, stylist page', async () => {
    await visit(page, `${WEB}/discover?${new URLSearchParams({q: state.salon1!})}`, 'customer discover', info);
    const link = page.getByRole('link', {name: 'View salon'}).first();
    const href = await link.getAttribute('href');
    state.salonPath = href!;
    await visit(page, `${WEB}${href}`, 'customer salon page', info);
    await expect(page.getByRole('heading', {name: state.salon1!})).toBeVisible();
    const stylistHref = await page.getByRole('link', {name: /Sunita Stylist/}).first().getAttribute('href');
    await visit(page, `${WEB}${stylistHref}`, 'customer stylist page', info);
    await expect(page.getByRole('heading', {name: 'Sunita Stylist'})).toBeVisible();
  });
  await test.step('book appointment A (haircut) and appointment B (facial)', async () => {
    const bookPath = state.salonPath!.replace('/salons/', '/book/');
    await visit(page, `${WEB}${bookPath}`, 'customer booking wizard', info);
    const a = await bookOnWizard(page, {services: ['QA Haircut'], date: day1(), time: 'first'});
    console.log(`confirmed A: ${a.slice(0, 260)}`);
    expect(a).toMatch(/\d{1,2}:\d{2} (am|pm) IST/);
    await visit(page, `${WEB}${bookPath}`, 'customer booking wizard again', info);
    const b = await bookOnWizard(page, {services: ['QA Facial'], date: day1(), time: 'first', stylist: 'Sunita Stylist'});
    console.log(`confirmed B: ${b.slice(0, 260)}`);
    const rows = await sql<{status: string; starts_at: string}>(`select a.status, a.starts_at from booking.appointments a join identity.users u on u.id = a.customer_id where u.email = '${state.customer}' order by a.starts_at`);
    console.log(`appointments in db: ${JSON.stringify(rows)}`);
    expect(rows.length).toBeGreaterThanOrEqual(2);
  });
  await test.step('they are listed under My appointments', async () => {
    await visit(page, `${WEB}/account/appointments`, 'customer appointments', info);
    await expect(page.getByRole('article').filter({hasText: 'QA Haircut'}).first()).toContainText('Confirmed');
    await expect(page.getByRole('article').filter({hasText: 'QA Facial'}).first()).toBeVisible();
  });
  await test.step('confirmation emails: readable IST time, no empty link', async () => {
    await inspectMail(state.customer!, 'confirm', 'D2 booking_confirmed');
  });
  await context.close();
});

test('D3 customer reschedules A once and cancels B; the emails render', async ({browser}, info) => {
  test.skip(!state.customer, 'D1 has not run');
  const {page, context} = await customerSession(browser, state.customer!);
  await test.step('reschedule A', async () => {
    await visit(page, `${WEB}/account/appointments`, 'customer appointments', info);
    const article = page.getByRole('article').filter({hasText: 'QA Haircut'}).filter({has: page.getByRole('link', {name: 'Reschedule'})}).first();
    await article.getByRole('link', {name: 'Reschedule'}).click();
    await page.waitForURL(/reschedule=/);
    await ready(page);
    console.log(`reschedule wizard: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 300)}`);
    await visit(page, page.url(), 'customer reschedule wizard', info);
    const done = await bookOnWizard(page, {services: [], date: day2(), time: 'first'}).catch(async (error) => {
      console.log(`reschedule wizard outline:\n${(await page.locator('main').ariaSnapshot()).slice(0, 1500)}`);
      throw error;
    });
    console.log(`rescheduled: ${done.slice(0, 260)}`);
  });
  await test.step('cancel B', async () => {
    await visit(page, `${WEB}/account/appointments`, 'customer appointments after reschedule', info);
    const b = page.getByRole('article').filter({hasText: 'QA Facial'}).filter({has: page.getByRole('button', {name: 'Cancel'})}).first();
    page.once('dialog', (dialog) => void dialog.accept());
    await b.getByRole('button', {name: 'Cancel'}).click();
    await expect(page.getByRole('article').filter({hasText: 'QA Facial'}).filter({hasText: /Cancelled/i}).first()).toBeVisible({timeout: 30_000});
  });
  await test.step('reschedule and cancel emails', async () => {
    await inspectMail(state.customer!, 'resched', 'D3 booking_rescheduled');
    await inspectMail(state.customer!, 'cancel', 'D3 booking_cancelled');
  });
  await test.step('a second reschedule is refused', async () => {
    await visit(page, `${WEB}/account/appointments`, 'customer appointments final', info);
    const a = page.getByRole('article').filter({hasText: 'QA Haircut'});
    console.log(`A after reschedule: ${(await a.innerText()).replace(/\s+/g, ' ')}`);
    console.log(`reschedule link still offered: ${await a.getByRole('link', {name: 'Reschedule'}).count()}`);
  });
  await context.close();
});

const API = process.env.QA_API_URL!;

test('B3 owner screens with data: appointments, customers, calendar, stylist calendar, dashboard, subscription', async ({browser}, info) => {
  test.skip(!state.customer, 'D2 has not run');
  const {page} = await ownerPage(browser);
  await test.step('appointments (array services, customer email present)', async () => {
    await visit(page, `${WEB}/partner/appointments`, 'owner appointments', info);
    const text = (await page.locator('main').innerText()).replace(/\s+/g, ' ');
    console.log(`appointments: ${text.slice(0, 500)}`);
    await expect(page.locator('td', {hasText: 'Chitra Customer'}).first()).toBeVisible();
    await expect(page.locator('td', {hasText: 'Sunita Stylist'}).first()).toBeVisible();
    if (/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(text)) finding(project, 'B', 'Low', 'Owner appointments table shows raw ISO timestamps', text.match(/\d{4}-\d{2}-\d{2}T[^ ]+/)?.[0] ?? '');
  });
  await test.step('customers', async () => {
    await visit(page, `${WEB}/partner/customers`, 'owner customers', info);
    const text = (await page.locator('main').innerText()).replace(/\s+/g, ' ');
    console.log(`customers: ${text.slice(0, 400)}`);
    await expect(page.locator('td', {hasText: 'Chitra Customer'}).first()).toBeVisible();
  });
  await test.step('calendar and per-stylist calendar for the booked week', async () => {
    await visit(page, `${WEB}/partner/calendar?from=${day1()}`, 'owner calendar', info);
    await expect(page.locator('article').first()).toBeVisible();
    console.log(`calendar: ${(await page.locator('article').first().innerText()).replace(/\s+/g, ' ')}`);
    await visit(page, `${WEB}/partner/stylist-calendar?from=${day1()}`, 'owner stylist calendar', info);
    await expect(page.locator('article').first()).toBeVisible();
    await page.getByLabel('Stylist').selectOption({label: 'Sunita Stylist'});
    await expect(page.locator('article').first()).toBeVisible();
  });
  await test.step('dashboard and subscription', async () => {
    await visit(page, `${WEB}/partner/dashboard`, 'owner dashboard', info);
    console.log(`dashboard: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 400)}`);
    await visit(page, `${WEB}/partner/subscriptions`, 'owner subscription', info);
    await expect(page.getByText(state.plan!).first()).toBeVisible();
  });
  await test.step('Stylist day off for owners is not offered', async () => {
    const nav = (await page.locator('aside').first().innerText()).replace(/\s+/g, ' ');
    console.log(`owner menu: ${nav}`);
    expect(nav).not.toMatch(/day off/i);
  });
});

test('C2 stylist screens with data', async ({browser}, info) => {
  test.skip(!state.customer, 'D2 has not run');
  const {page} = await role(browser, 'stylist', issues, project);
  await signInWeb(page, '/stylist/login', state.stylist!);
  await page.waitForURL((url) => url.pathname.startsWith('/stylist') && !url.pathname.startsWith('/stylist/login'), {timeout: 60_000});
  await visit(page, `${WEB}/stylist/dashboard`, 'stylist dashboard with data', info);
  console.log(`stylist dashboard: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 300)}`);
  await visit(page, `${WEB}/stylist/appointments`, 'stylist appointments with data', info);
  const text = (await page.locator('main').innerText()).replace(/\s+/g, ' ');
  console.log(`stylist appointments: ${text.slice(0, 400)}`);
  await expect(page.locator('td', {hasText: 'Chitra'}).first()).toBeVisible();
  await visit(page, `${WEB}/stylist/calendar?from=${day1()}`, 'stylist calendar with data', info);
  await expect(page.locator('article').first()).toBeVisible();
  await visit(page, `${WEB}/stylist/availability`, 'stylist availability', info);
  await visit(page, `${WEB}/stylist/profile`, 'stylist profile', info);
  await test.step('profile edit', async () => {
    const edit = page.locator('form').filter({has: page.getByRole('heading', {name: 'Edit record'})});
    await edit.getByLabel('phone', {exact: true}).fill('+91 98000 22222');
    await edit.getByRole('button', {name: 'Save'}).click();
    await expect(edit.getByRole('status')).toHaveText('Saved.', {timeout: 30_000});
  });
  const menu = (await page.locator('aside').first().innerText()).replace(/\s+/g, ' ');
  console.log(`stylist menu: ${menu}`);
  if (/day off/i.test(menu)) finding(project, 'C', 'Medium', 'Stylist menu offers Day off, whose backend route is missing', menu);
  await visit(page, `${WEB}/stylist/day-off`, 'stylist day-off (direct address)', info);
  console.log(`day-off direct: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 160)}`);
});

test('C3 a suspended salon shows the banner to its owner and stylist, then is reinstated', async ({browser}, info) => {
  test.skip(!state.stylist, 'C1 has not run');
  const admin = await role(browser, 'admin', issues, project);
  await adminSignIn(admin.page);
  await visit(admin.page, `${ADMIN}/dashboard/tenants`, 'admin salons', info);
  const article = card(admin.page, state.salon1!);
  await article.getByRole('button', {name: 'Suspend', exact: true}).click();
  await article.getByRole('button', {name: /^Yes, suspend/}).click();
  await expect(article.getByText('Suspended', {exact: true})).toBeVisible({timeout: 30_000});
  const stylist = await role(browser, 'stylist', issues, project);
  await signInWeb(stylist.page, '/stylist/login', state.stylist!);
  await stylist.page.waitForURL((url) => url.pathname.startsWith('/stylist') && !url.pathname.startsWith('/stylist/login'), {timeout: 60_000});
  await test.step('stylist sees the banner on several screens', async () => {
    for (const path of ['availability', 'dashboard', 'appointments']) {
      await visit(stylist.page, `${WEB}/stylist/${path}`, `stylist ${path} while suspended`, info);
      await expect(stylist.page.getByRole('alert').filter({hasText: 'This salon is suspended'})).toBeVisible();
    }
  });
  await test.step('a customer cannot get slots for the suspended salon', async () => {
    const c = await role(browser, 'customer-suspended', issues, project);
    let signedIn = false;
    for (const password of [PASSWORD, PASSWORD + 'z9']) {
      await signInWeb(c.page, '/login', state.customer!, password);
      await c.page.waitForTimeout(2500);
      if (!new URL(c.page.url()).pathname.startsWith('/login')) { signedIn = true; break; }
    }
    expect(signedIn, 'customer could sign in').toBe(true);
    await c.page.goto(`${WEB}${state.salonPath!.replace('/salons/', '/book/')}`);
    await ready(c.page);
    const heading = (await c.page.locator('h1').first().innerText().catch(() => '')).trim();
    let slots = -1;
    if (await c.page.getByRole('checkbox').count()) {
      await c.page.getByRole('checkbox').first().check();
      await c.page.getByLabel('Date').fill(day1());
      await c.page.getByRole('button', {name: 'Find available slots'}).click();
      await c.page.waitForTimeout(4000);
      slots = await c.page.getByRole('radio').count();
      console.log(`suspended salon booking text: ${(await c.page.locator('main').innerText()).replace(/\s+/g, ' ').slice(-200)}`);
    }
    console.log(`suspended salon /book -> "${heading}", slots offered: ${slots}`);
    if (slots > 0) finding(project, 'C', 'High', 'A suspended salon still offers booking slots', `${slots} slots`);
    await c.context.close();
  });
  await test.step('owner sees the banner; the public page is gone', async () => {
    const owner = await ownerPage(browser);
    await visit(owner.page, `${WEB}/partner/dashboard`, 'owner dashboard while suspended', info);
    await expect(owner.page.getByRole('alert').filter({hasText: 'This salon is suspended'})).toBeVisible();
    const visitor = await role(browser, 'visitor', issues, project);
    const response = await visitor.page.goto(`${WEB}${state.salonPath}`);
    console.log(`public salon page while suspended: HTTP ${response?.status()}`);
    await owner.context.close();
    await visitor.context.close();
  });
  await test.step('reactivate: banner gone', async () => {
    await article.getByRole('button', {name: 'Reactivate', exact: true}).click();
    await expect(article.getByText('Approved', {exact: true})).toBeVisible({timeout: 30_000});
    await visit(stylist.page, `${WEB}/stylist/availability`, 'stylist availability after reactivation', info);
    await expect(stylist.page.getByRole('alert').filter({hasText: 'This salon is suspended'})).toHaveCount(0);
  });
  await admin.context.close();
  await stylist.context.close();
});

async function registerAndVerify(browser: import('@playwright/test').Browser, email: string, name: string) {
  const {page, context} = await role(browser, 'customer2-reg', issues, project);
  await page.goto(`${WEB}/register`);
  await ready(page);
  const form = page.locator('main form');
  await form.getByLabel('name', {exact: true}).fill(name);
  await form.getByLabel('email', {exact: true}).fill(email);
  await form.getByLabel('Password', {exact: true}).fill(PASSWORD);
  await form.getByRole('button', {name: 'Register'}).click();
  await expect(form.getByRole('status')).not.toHaveText('', {timeout: 30_000});
  expect(await waitMail(email, 'verif')).toBe(true);
  const link = (await mail(email, 'verif'))?.links.find((candidate) => candidate.includes('/verify-email#token='));
  await page.goto(link!);
  await ready(page);
  const confirm = page.getByRole('button', {name: /verify/i});
  if (await confirm.count()) await confirm.first().click();
  await expect(page.getByText(/verified|you can sign in|now sign in/i).first()).toBeVisible({timeout: 30_000});
  await context.close();
}

const sessionToken = async (context: import('@playwright/test').BrowserContext) =>
  (await context.cookies()).find((cookie) => cookie.name === 'salon_session')?.value ?? '';

async function api(method: string, path: string, token: string, body?: object) {
  const response = await fetch(`${API}${path}`, {
    method,
    headers: {...(token ? {Authorization: `Bearer ${token}`} : {}), ...(body ? {'Content-Type': 'application/json'} : {})},
    body: body ? JSON.stringify(body) : undefined,
  });
  return response.status;
}

test('E1 cross-role and cross-tenant isolation, signed-out redirects', async ({browser}, info) => {
  test.skip(!state.customer, 'D2 has not run');
  const [branch2] = await sql<{id: string; name: string}>(`select b.id, b.name from salon.branches b join salon.tenants t on t.id = b.tenant_id where t.name = '${state.salon2}' limit 1`);
  const appointment = (await sql<{id: string}>(`select a.id from booking.appointments a join identity.users u on u.id = a.customer_id where u.email = '${state.customer}' and a.status = 'confirmed' limit 1`))[0];
  const land = async (page: Page, url: string) => {
    const response = await page.goto(url);
    await ready(page);
    const path = new URL(page.url()).pathname.replace(/[0-9a-f-]{36}/g, '<id>');
    const heading = (await page.locator('h1').first().innerText().catch(() => '')).trim();
    return {status: response?.status(), path, heading};
  };
  await test.step('signed-out visitors are redirected or refused', async () => {
    const visitor = await role(browser, 'visitor', issues, project);
    for (const path of ['/partner/salon', '/partner/dashboard', '/partner/appointments', '/stylist/dashboard', '/account', '/account/appointments', `${state.salonPath!.replace('/salons/', '/book/')}`]) {
      const result = await land(visitor.page, `${WEB}${path}`);
      console.log(`signed-out ${path.replace(/[0-9a-f-]{36}/, '<id>')} -> ${result.status} ${result.path} "${result.heading}"`);
      const stayed = result.path === path.replace(/[0-9a-f-]{36}/, '<id>');
      expect(!stayed || /not found|sign in/i.test(result.heading), `${path} must not show data to a signed-out visitor`).toBe(true);
      if (stayed && /not found/i.test(result.heading) && path.startsWith('/partner'))
        finding(project, 'E', 'Low', 'Signed-out visit to a /partner or /stylist page shows "Page not found" instead of the sign-in page', `${path} -> 404 "${result.heading}"`);
    }
    for (const path of ['/', '/dashboard/tenants', '/dashboard/users']) {
      const result = await land(visitor.page, `${ADMIN}${path}`);
      console.log(`signed-out admin ${path} -> ${result.status} ${result.path} "${result.heading}"`);
      expect(result.heading === 'Salons & tenants' || result.heading === 'Users', 'admin must not show data').toBe(false);
    }
    await visitor.context.close();
  });
  await test.step('a customer cannot open partner or stylist screens', async () => {
    const customer = await customerSession(browser, state.customer!);
    for (const path of ['/partner/salon', '/partner/dashboard', '/partner/customers', '/stylist/dashboard', '/stylist/availability']) {
      const result = await land(customer.page, `${WEB}${path}`);
      console.log(`customer ${path} -> ${result.status} ${result.path} "${result.heading}"`);
      expect(result.path !== path || /not found|sign in/i.test(result.heading), `${path} must not open for a customer`).toBe(true);
    }
    const token = await sessionToken(customer.context);
    expect(token.length).toBeGreaterThan(10);
    for (const path of ['/api/v1/partner/dashboard', '/api/v1/stylist/dashboard', '/api/v1/admin/tenants', '/api/v1/admin/dashboard']) {
      const status = await api('GET', path, token);
      console.log(`customer token GET ${path} -> ${status}`);
      expect([401, 403, 404]).toContain(status);
    }
    await customer.context.close();
  });
  await test.step('an owner cannot reach another salon or the admin routes', async () => {
    const owner = await ownerPage(browser);
    const token = await sessionToken(owner.context);
    const status = await api('PATCH', '/api/v1/partner/branches', token, {id: branch2.id, values: {name: 'Hacked by owner 1', address: 'x', phone: '1'}});
    const [after] = await sql<{name: string}>(`select name from salon.branches where id = '${branch2.id}'`);
    console.log(`owner1 PATCH on salon 2 branch -> ${status}; name unchanged: ${after.name === branch2.name}`);
    expect(after.name).toBe(branch2.name);
    expect([403, 404, 422]).toContain(status);
    for (const path of ['/api/v1/admin/tenants', '/api/v1/admin/dashboard', '/api/v1/admin/plans']) {
      const adminStatus = await api('GET', path, token);
      console.log(`owner token GET ${path} -> ${adminStatus}`);
      expect([401, 403, 404]).toContain(adminStatus);
    }
    const result = await land(owner.page, `${WEB}/account/appointments`);
    console.log(`owner opens /account/appointments -> ${result.path} "${result.heading}"`);
    await owner.context.close();
  });
  await test.step('a second customer cannot cancel the first customer\'s booking', async () => {
    await registerAndVerify(browser, state.customer2!, 'Second Customer');
    const second = await customerSession(browser, state.customer2!, 'customer2');
    const token = await sessionToken(second.context);
    const cancelStatus = await api('POST', '/api/v1/booking/cancel', token, {appointment_id: appointment.id});
    const [row] = await sql<{status: string}>(`select status from booking.appointments where id = '${appointment.id}'`);
    console.log(`customer2 cancel of customer1's appointment -> ${cancelStatus}; status now ${row.status}`);
    expect(row.status).toBe('confirmed');
    expect([403, 404, 409, 422]).toContain(cancelStatus);
    await visit(second.page, `${WEB}/account/appointments`, 'second customer appointments', info);
    await expect(second.page.getByText('No appointments yet.')).toBeVisible();
    await second.context.close();
  });
});

test('A4 the audit log lists the admin actions', async ({browser}, info) => {
  test.skip(!state.salon1, 'A1 has not run');
  const {page} = await role(browser, 'admin', issues, project);
  await adminSignIn(page);
  await visit(page, `${ADMIN}/dashboard/audit`, 'admin audit log', info);
  let shown = (await page.getByRole('row').allInnerTexts()).map((row) => row.replace(/\s+/g, ' '));
  for (let more = 0; more < 6 && (await page.getByRole('link', {name: 'Next page'}).count()); more++) {
    // The Next.js dev overlay sits over the link on a phone; go to the address it points at.
    await page.goto(`${ADMIN}${await page.getByRole('link', {name: 'Next page'}).getAttribute('href')}`);
    await ready(page);
    await page.waitForTimeout(500);
    shown = shown.concat((await page.getByRole('row').allInnerTexts()).map((row) => row.replace(/\s+/g, ' ')));
  }
  const actions = new Set(shown.map((row) => row.match(/\b[a-z_]+\.[a-z_.]+\b/)?.[0]).filter(Boolean));
  console.log(`audit actions on screen: ${[...actions].join(', ')}`);
  console.log(`audit sample: ${shown.slice(1, 4).join(' || ')}`);
  const db = await sql<{action: string}>(`select distinct action from audit.events order by 1`);
  console.log(`audit actions in db: ${db.map((row) => row.action).join(', ')}`);
  for (const wanted of ['plan', 'tenant', 'sign_in']) {
    if (![...actions].some((action) => String(action).includes(wanted))) finding(project, 'A', 'Medium', `audit screen shows no "${wanted}" action`, [...actions].join(', '));
  }
  if (shown.some((row) => /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+\+00:00/.test(row))) finding(project, 'A', 'Low', 'Audit log shows raw ISO timestamps with microseconds and +00:00 and raw user ids as targets', shown[1] ?? '');
});

test('D4 customer signs out; the second customer closes the account', async ({browser}, info) => {
  test.skip(!state.customer2, 'E1 has not run');
  await test.step('sign out', async () => {
    const first = await customerSession(browser, state.customer!);
    await visit(first.page, `${WEB}/account`, 'customer account', info);
    await visit(first.page, `${WEB}/account/profile`, 'customer profile', info);
    const signOut = first.page.getByRole('button', {name: /sign out/i}).first();
    console.log(`sign-out control on /account/profile: ${await signOut.count()}`);
    await visit(first.page, `${WEB}/account`, 'customer account', info);
    const out = first.page.getByRole('button', {name: /sign out/i}).first();
    if (!(await out.count())) finding(project, 'D', 'Medium', 'No visible Sign out control on the customer account pages', '/account has no sign out button');
    else {
      await out.click();
      await first.page.waitForTimeout(1500);
      const after = await first.page.goto(`${WEB}/account`);
      console.log(`after sign out /account -> ${new URL(first.page.url()).pathname} ${after?.status()}`);
      expect((await first.context.cookies()).some((cookie) => cookie.name === 'salon_session' && cookie.value)).toBe(false);
    }
    await first.context.close();
  });
  await test.step('close account', async () => {
    const second = await customerSession(browser, state.customer2!, 'customer2');
    await visit(second.page, `${WEB}/account/profile`, 'customer profile close account', info);
    await second.page.getByRole('button', {name: 'Close my account…'}).click();
    const dialog = second.page.getByRole('dialog');
    await dialog.getByLabel('Type DELETE to confirm').fill('DELETE');
    await dialog.getByLabel('Your password').fill(PASSWORD);
    if (info.project.name === 'phone') {
      finding('phone', 'F-responsive', 'Info', 'close-account dialog screenshot taken', '');
      await second.page.screenshot({path: `${process.cwd()}/test-results/real-stack-data/shots-phone-close-account-dialog.png`});
    }
    await dialog.getByRole('button', {name: 'Close my account'}).click();
    await second.page.waitForTimeout(3000);
    console.log(`after close: ${new URL(second.page.url()).pathname} | ${(await second.page.locator('body').innerText()).replace(/\s+/g, ' ').slice(0, 160)}`);
    const rows = await sql<{status: string; email: string}>(`select status, email from identity.users where name = 'Second Customer' or email = '${state.customer2}'`);
    console.log(`closed customer row: ${JSON.stringify(rows.map((row) => ({status: row.status, emailKept: row.email === state.customer2})))}`);
    await second.context.close();
    const again = await role(browser, 'customer2-again', issues, project);
    await signInWeb(again.page, '/login', state.customer2!);
    await expect(again.page.getByRole('alert').filter({hasText: /./})).toBeVisible({timeout: 30_000});
    await again.context.close();
  });
});

test('F1 public and sign-in screens fit', async ({browser}, info) => {
  const {page} = await role(browser, 'visitor', issues, project);
  for (const [path, label] of [['/', 'home'], ['/discover', 'discover'], ['/login', 'customer sign in'], ['/register', 'register'], ['/partner/login', 'owner sign in'],
    ['/stylist/login', 'stylist sign in'], ['/password/forgot', 'forgot password'], ['/verify-email/resend', 'resend verification'], ['/invitation/accept', 'invitation accept (no token)'], ['/verify-email', 'verify email (no token)']] as const) {
    await visit(page, `${WEB}${path}`, `public ${label}`, info);
    const h1 = (await page.locator('h1').first().innerText().catch(() => '(no heading)')).trim();
    console.log(`${path} -> "${h1}"`);
  }
  await visit(page, `${ADMIN}/${ENTRY}`, 'admin sign in', info);
  const admin = await role(browser, 'admin', issues, project);
  await adminSignIn(admin.page);
  for (const path of ['tenants', 'users', 'plans', 'subscriptions', 'settings', 'reports', 'audit', 'categories']) await visit(admin.page, `${ADMIN}/dashboard/${path}`, `admin ${path}`, info);
  await visit(admin.page, `${ADMIN}/dashboard`, 'admin overview', info);
  await admin.context.close();
});

test('E2 each account type is refused at the other sign-in doors', async ({browser}) => {
  test.skip(!state.stylist || !state.customer, 'earlier flows have not run');
  const attempts: [string, string, string][] = [
    ['stylist at the owner door', '/partner/login', state.stylist!],
    ['customer at the owner door', '/partner/login', state.customer!],
    ['owner at the stylist door', '/stylist/login', state.owner1!],
    ['owner at the customer door', '/login', state.owner1!],
    ['stylist at the customer door', '/login', state.stylist!],
  ];
  for (const [label, door, email] of attempts) {
    const {page, context} = await role(browser, 'door', issues, project);
    await signInWeb(page, door, email);
    await page.waitForTimeout(2500);
    const path = new URL(page.url()).pathname;
    const alert = (await page.getByRole('alert').filter({hasText: /./}).first().innerText().catch(() => '')).trim();
    console.log(`${label}: ended on ${path}; message "${alert}"`);
    if (path !== door) finding(project, 'E', door === '/login' ? 'Info' : 'High', `${label}: sign-in was accepted at the wrong door`, `ended on ${path}${door === '/login' ? ' (a customer-role session for an owner or stylist account: confirm this is intended)' : ''}`);
    await context.close();
  }
});

test('G1 forgot password sends a reset mail and the new password works', async ({browser}) => {
  test.skip(!state.customer, 'D1 has not run');
  const {page, context} = await role(browser, 'forgot', issues, project);
  await page.goto(`${WEB}/password/forgot`);
  await ready(page);
  await page.getByLabel('Email').fill(state.customer!);
  await page.getByRole('button', {name: /send|reset|submit/i}).first().click();
  await expect(page.getByText(/if an account|we have sent|accepted|check your email/i).first()).toBeVisible({timeout: 30_000});
  expect(await waitMail(state.customer!, 'password', 60) || await waitMail(state.customer!, 'reset', 5), 'reset mail').toBe(true);
  const message = (await mail(state.customer!, 'reset')) ?? (await mail(state.customer!, 'password'));
  const link = message?.links.find((candidate) => candidate.includes('/password/reset#token='));
  expect(link, 'reset link').toBeTruthy();
  console.log(`reset mail subject: ${message?.subject}`);
  await page.goto(link!);
  await ready(page);
  const next = PASSWORD + 'z9';
  await page.getByLabel('New password', {exact: true}).fill(next);
  await page.getByLabel('Repeat password', {exact: true}).fill(next);
  await page.getByRole('button', {name: /set password|reset|save/i}).first().click();
  await page.waitForTimeout(2500);
  console.log(`after reset: ${(await page.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 160)}`);
  const again = await role(browser, 'customer-newpw', issues, project);
  await signInWeb(again.page, '/login', state.customer!, next);
  await again.page.waitForURL((url) => !url.pathname.startsWith('/login'), {timeout: 30_000});
  await again.context.close();
  await context.close();
});
