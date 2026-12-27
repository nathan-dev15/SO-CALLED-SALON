import {readdirSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {moduleFor} from '../features/management/config';
import {bookingTitle, customerTitle, screenTitle} from './titles';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));

const signedInAs = (role: string, permissions: string[] = []) => {
  jar.get.mockReturnValue({value: 'test-token'});
  stubBackend({SESSION_ENDPOINT: {body: {role, permissions}}});
};
const services = screenTitle('TENANT_ADMIN', 'services');

describe('web page titles', () => {
  beforeEach(() => jar.get.mockReturnValue(undefined));

  it('names a screen to the session that may open it', async () => {
    signedInAs('TENANT_ADMIN', ['tenant_admin.services.read']);
    await expect(services()).resolves.toEqual({title: 'Services'});
  });

  it('gives no name to a visitor, another role or a missing permission', async () => {
    await expect(services()).resolves.toEqual({});
    signedInAs('STYLIST', ['tenant_admin.services.read']);
    await expect(services()).resolves.toEqual({});
    signedInAs('TENANT_ADMIN');
    await expect(services()).resolves.toEqual({});
    await expect(customerTitle('My profile')()).resolves.toEqual({});
  });

  it('names a released screen of the owner portal, such as Customers', async () => {
    signedInAs('TENANT_ADMIN', ['tenant_admin.customers.read']);
    await expect(screenTitle('TENANT_ADMIN', 'customers')()).resolves.toEqual({title: 'Customers'});
  });

  it('gives no name to a screen that does not exist', async () => {
    signedInAs('TENANT_ADMIN', ['tenant_admin.secrets.read']);
    await expect(screenTitle('TENANT_ADMIN', 'secrets')()).resolves.toEqual({});
  });

  it('names a customer page to a customer', async () => {
    signedInAs('CUSTOMER');
    await expect(customerTitle('My profile')()).resolves.toEqual({title: 'My profile'});
  });

  it('names a booking page only while booking is on', () => {
    vi.stubEnv('BOOKING_ENABLED', 'false');
    expect(bookingTitle('Create account')()).toEqual({});
    vi.stubEnv('BOOKING_ENABLED', 'true');
    expect(bookingTitle('Create account')()).toEqual({title: 'Create account'});
  });
});

// A screen that is served is a page file that renders <ManagementPage role slug> (or <DayOffPage role>, whose slug is
// 'day-off' for the stylist and 'stylist-day-off' for the owner). Without screenTitle in that file the browser tab
// says only "SO-CALLED SALON", as on every other page; with a fixed `metadata` it names the screen to anyone who asks
// for the address, even when the answer is a 404.
const screenAreas: [area: string, dir: string, role: string][] = [
  ['partner', 'app/partner/(console)', 'TENANT_ADMIN'],
  ['stylist', 'app/stylist', 'STYLIST'],
];
const screenPages = screenAreas.flatMap(([, dir, areaRole]) =>
  readdirSync(join(import.meta.dirname, '..', dir), {withFileTypes: true})
    .filter((entry) => entry.isDirectory())
    .flatMap((entry) => {
      const file = `${dir}/${entry.name}/page.tsx`;
      let source: string;
      try {
        source = readFileSync(join(import.meta.dirname, '..', file), 'utf8');
      } catch {
        return [];
      }
      const managed = /<(?:Management|Partner)Page (?:role="(\w+)" )?slug="([\w-]+)"/.exec(source);
      const dayOff = /<DayOffPage role="(\w+)"/.exec(source);
      const role = managed?.[1] ?? dayOff?.[1] ?? (managed || dayOff ? areaRole : undefined);
      const slug = managed?.[2] ?? (role === 'TENANT_ADMIN' ? 'stylist-day-off' : 'day-off');
      return role && (managed || dayOff) ? [{file, role, slug, source}] : [];
    }),
);

describe('page titles of the owner and stylist screens', () => {
  it('finds the screen pages', () => {
    expect(screenPages.length).toBeGreaterThan(10);
  });

  it.each(screenPages.filter(({role, slug}) => moduleFor(role, slug)))('$file names itself in the title', ({role, slug, source}) => {
    expect(source).toMatch(new RegExp(`generateMetadata\\s*=\\s*screenTitle\\(\\s*'${role}'\\s*,\\s*'${slug}'\\s*\\)`));
  });
});
