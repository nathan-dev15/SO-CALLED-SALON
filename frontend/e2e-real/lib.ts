import {execFile} from 'node:child_process';
import {appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {promisify} from 'node:util';
import {expect, type Browser, type BrowserContext, type Page, type TestInfo} from '@playwright/test';

const run = promisify(execFile);

function required(name: string) {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set. Run this through scripts/qa-real-stack/job.sh so the stack settings are present.`);
  return value;
}

export const WEB = required('QA_WEB_URL');
export const ADMIN = required('QA_ADMIN_URL');
export const ENTRY = required('ADMIN_ENTRY_TOKEN');
export const PASSWORD = required('QA_PASSWORD');
export const ADMIN_EMAIL = required('QA_ADMIN_EMAIL');
export const ADMIN_PASSWORD = required('QA_ADMIN_PASSWORD');
export const OUT = resolve(__dirname, '../test-results/real-stack-data');
const QA = resolve(__dirname, '../../scripts/qa-real-stack/qa.py');

/** Runs scripts/qa-real-stack/qa.py (database, mail folder, authenticator code). Never log what it returns for tokens. */
export async function qa(...args: string[]): Promise<string> {
  const {stdout} = await run('python', [QA, ...args], {timeout: 60_000, env: process.env, maxBuffer: 20_000_000});
  return stdout.trim();
}
export const sql = async <T = Record<string, unknown>>(statement: string): Promise<T[]> => JSON.parse(await qa('sql', statement));

export type Finding = {project: string; flow: string; severity: string; title: string; detail: string};
export function finding(project: string, flow: string, severity: string, title: string, detail = '') {
  mkdirSync(OUT, {recursive: true});
  appendFileSync(join(OUT, 'findings.jsonl'), JSON.stringify({project, flow, severity, title, detail} satisfies Finding) + '\n');
  console.log(`FINDING [${severity}] ${flow}: ${title}${detail ? ' - ' + detail.slice(0, 300) : ''}`);
}

/** Collects what a browser context saw: unhandled page errors, console errors, failed requests and 5xx answers. */
export type Issues = string[];
const noise = /favicon|Download the React DevTools|\[HMR\]|\[Fast Refresh\]/i;

export function track(context: BrowserContext, label: string, issues: Issues) {
  const where = (page: Page) => {
    try { return new URL(page.url()).pathname; } catch { return '?'; }
  };
  context.on('weberror', (error) => issues.push(`${label} pageerror at ${where(error.page()!)}: ${String(error.error()).slice(0, 300)}`));
  context.on('console', (message) => {
    if (message.type() === 'error' && !noise.test(message.text()))
      issues.push(`${label} console.error at ${where(message.page()!)}: ${message.text().slice(0, 300)}`);
  });
  context.on('response', (response) => {
    if (response.status() >= 500) issues.push(`${label} HTTP ${response.status()} ${response.request().method()} ${new URL(response.url()).pathname}`);
  });
  context.on('requestfailed', (request) => {
    const failure = request.failure()?.errorText ?? '';
    if (!/ERR_ABORTED/.test(failure) && !noise.test(request.url()))
      issues.push(`${label} requestfailed ${request.method()} ${new URL(request.url()).pathname}: ${failure}`);
  });
}

/** A fresh browser context (same viewport and touch settings as the project) with issue tracking. */
export async function role(browser: Browser, label: string, issues: Issues, project: string) {
  const context = await browser.newContext({extraHTTPHeaders: {'x-forwarded-for': `203.0.113.${(Math.abs(hash(label + project)) % 200) + 10}`}});
  track(context, `${project}/${label}`, issues);
  const page = await context.newPage();
  return {context, page};
}

function hash(text: string) {
  let value = 0;
  for (const char of text) value = (value * 31 + char.charCodeAt(0)) | 0;
  return value;
}

export async function ready(page: Page) {
  await page.waitForLoadState('load');
  try {
    await page.waitForFunction(
      () => [...document.querySelectorAll('input, button, a, select')].some((element) => Object.keys(element).some((key) => key.startsWith('__reactProps'))),
      undefined,
      {timeout: 20_000},
    );
  } catch {
    // A page with nothing interactive has nothing to hydrate.
  }
}

/** Page-level sideways scroll, and elements that stick out of the viewport outside a scrolling box. */
export async function fit(page: Page) {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const scrolls = (element: Element | null): boolean => {
      for (let node = element; node && node !== document.body; node = node.parentElement) {
        const style = getComputedStyle(node);
        if (/(auto|scroll|hidden|clip)/.test(style.overflowX) && node !== document.documentElement) return true;
      }
      return false;
    };
    const describe = (element: Element) => {
      const text = (element.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 30);
      return `${element.tagName.toLowerCase()}${element.id ? '#' + element.id : ''}${text ? ` "${text}"` : ''}`;
    };
    const offenders = [...document.body.querySelectorAll('*')]
      .filter((element) => {
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.position !== 'fixed' &&
          (rect.right > width + 1 || rect.left < -1) && !scrolls(element);
      })
      .slice(0, 4)
      .map(describe);
    return {sideways: document.documentElement.scrollWidth > width + 1, scrollWidth: document.documentElement.scrollWidth, width, offenders};
  });
}

const slug = (text: string) => text.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 60);

/** Opens a screen, waits for it, checks the fit (phone only) and keeps a screenshot of phone screens. */
export async function visit(page: Page, url: string, label: string, info: TestInfo) {
  const response = await page.goto(url, {waitUntil: 'domcontentloaded'});
  await ready(page);
  await page.waitForTimeout(400);
  const project = info.project.name;
  if (project === 'phone') {
    const measured = await fit(page);
    if (measured.sideways || measured.offenders.length) {
      finding(project, 'F-responsive', 'Medium', `${label}: sideways scroll or cut-off content at 390px`,
        `scrollWidth ${measured.scrollWidth} vs ${measured.width}; ${measured.offenders.join(' | ')}`);
    }
    mkdirSync(join(OUT, 'shots', project), {recursive: true});
    await page.screenshot({path: join(OUT, 'shots', project, `${slug(label)}.png`), fullPage: true});
  }
  return response;
}

/** A code is accepted once: the API refuses a replay inside the same 30 second step, so wait for the next step. */
export async function totp() {
  const file = join(OUT, 'totp-last-step.txt');
  mkdirSync(OUT, {recursive: true});
  const last = existsSync(file) ? Number(readFileSync(file, 'utf8')) : 0;
  let step = Math.floor(Date.now() / 30_000);
  if (step <= last) {
    await new Promise((done) => setTimeout(done, (last + 1) * 30_000 - Date.now() + 1_500));
    step = Math.floor(Date.now() / 30_000);
  }
  const code = await qa('totp');
  if (!/^\d{6}$/.test(code)) throw new Error('No authenticator code');
  writeFileSync(file, String(step));
  return code;
}

export async function adminSignIn(page: Page) {
  await page.goto(`${ADMIN}/${ENTRY}`);
  await ready(page);
  await page.getByLabel('Email').fill(ADMIN_EMAIL);
  await page.getByLabel('Password').fill(ADMIN_PASSWORD);
  await page.getByLabel('Authenticator code').fill(await totp());
  await page.getByRole('button', {name: 'Sign in'}).click();
  await page.waitForURL(`${ADMIN}/dashboard/**`, {timeout: 60_000});
}

/** An outline of what is on screen, for working out labels. */
export async function outline(page: Page, limit = 3500) {
  const text = await page.locator('body').ariaSnapshot();
  return text.length > limit ? text.slice(0, limit) + '\n...' : text;
}

export {expect};

/** Waits for the email worker to write a message to `recipient` whose subject contains `part`. */
export async function waitMail(recipient: string, part: string, seconds = 60) {
  const deadline = Date.now() + seconds * 1000;
  while (Date.now() < deadline) {
    const subjects: string[] = JSON.parse(await qa('mails', recipient));
    if (subjects.some((subject) => subject.toLowerCase().includes(part.toLowerCase()))) return true;
    await new Promise((done) => setTimeout(done, 1500));
  }
  return false;
}

export type Mail = {subject: string; to: string; text: string; html: string; links: string[]; empty_href: boolean} | null;
export const mail = async (recipient: string, part = ''): Promise<Mail> => JSON.parse(await qa('mail', recipient, part));

export async function fillForm(form: import('@playwright/test').Locator, values: Record<string, string>) {
  for (const [label, value] of Object.entries(values)) await form.getByLabel(label, {exact: true}).fill(value);
}

/** Opens the newest invitation link sent to `email` and sets the password. Returns the heading text seen after. */
export async function acceptInvitation(page: Page, email: string, subjectPart = 'invit') {
  expect(await waitMail(email, subjectPart), `an invitation mail for ${email}`).toBe(true);
  const message = await mail(email, subjectPart);
  const link = message?.links.find((candidate) => candidate.includes('/invitation/accept#token='));
  if (!link) throw new Error(`no invitation link in the mail for ${email}`);
  await page.goto(link);
  await ready(page);
  await page.getByLabel('New password', {exact: true}).fill(PASSWORD);
  await page.getByLabel('Repeat password', {exact: true}).fill(PASSWORD);
  await page.getByRole('button', {name: 'Set password'}).click();
  return link;
}

export async function signInWeb(page: Page, loginPath: string, email: string, password = PASSWORD) {
  await page.goto(`${WEB}${loginPath}`);
  await ready(page);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', {name: 'Sign in'}).click();
}

/** Fills the generic "Add record" form (inputs and selects) and saves. Returns the status text. */
export async function addRecord(page: Page, values: Record<string, string>, heading = 'Add record') {
  const form = page.locator('form').filter({has: page.getByRole('heading', {name: heading})}).first();
  for (const [label, value] of Object.entries(values)) {
    const field = form.locator(`[name="${label.replaceAll(' ', '_')}"]`);
    const tag = await field.evaluate((element) => element.tagName.toLowerCase());
    if (tag === 'select') await field.selectOption({label: value});
    else await field.fill(value);
  }
  const answered = page.waitForResponse((response) => response.request().method() === 'POST', {timeout: 30_000});
  await form.getByRole('button', {name: 'Save'}).click();
  await answered;
  const status = form.getByRole('status');
  await expect(form.getByRole('button', {name: 'Save'})).toBeEnabled({timeout: 30_000});
  await expect(status).not.toHaveText('', {timeout: 30_000});
  await page.waitForTimeout(300);
  return (await status.innerText()).trim();
}

/** Drives the booking wizard on /book/<id> up to the confirmation. Returns the text of the confirmation. */
export async function bookOnWizard(page: Page, o: {services: string[]; date: string; time: string; stylist?: string}) {
  for (const service of o.services) await page.getByRole('checkbox', {name: new RegExp(`^${service} ·`)}).check();
  if (o.stylist) await page.getByLabel('Stylist').selectOption({label: o.stylist});
  await page.getByLabel('Date').fill(o.date);
  await page.getByRole('button', {name: 'Find available slots'}).click();
  const radio = o.time === 'first' ? page.getByRole('radio').first() : page.getByRole('radio', {name: o.time});
  await radio.check({timeout: 30_000});
  await page.getByRole('button', {name: 'Reserve temporarily'}).click();
  await expect(page.getByRole('button', {name: 'Confirm appointment'})).toBeVisible({timeout: 30_000});
  await page.getByRole('button', {name: 'Confirm appointment'}).click();
  await expect(page.getByRole('heading', {name: 'Appointment confirmed'})).toBeVisible({timeout: 30_000});
  return (await page.locator('main').innerText()).replace(/\s+/g, ' ');
}
