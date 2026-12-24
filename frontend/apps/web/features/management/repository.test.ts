import {beforeEach, describe, expect, it, vi} from 'vitest';
import {ownerAppointments, ownerCustomers} from '../../../../test/backend-rows';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor, type modules} from './config';
import {authorize, readModule, salonSuspended, stylistSalonSuspended} from './repository';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const owner = {role: 'TENANT_ADMIN', permissions: ['tenant_admin.services.read']};
const withBackend = (session: object, services: unknown = {}) =>
  stubBackend({SESSION_ENDPOINT: {body: session}, TENANT_ADMIN_SERVICES_PATH: {body: services}});

describe('management access', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  it('allows a role that holds the permission', async () => {
    withBackend(owner);
    await expect(authorize('TENANT_ADMIN', 'services')).resolves.toMatchObject({token: 'test-token'});
  });

  it.each([
    ['another role', {...owner, role: 'STYLIST'}, false],
    ['a missing read permission', {...owner, permissions: []}, false],
    ['a write without the write permission', owner, true],
    ['an unreadable session response', {role: 'OWNER'}, false],
  ])('refuses %s', async (_label, session, write) => {
    withBackend(session);
    await expect(authorize('TENANT_ADMIN', 'services', write)).rejects.toThrow('NOT_FOUND');
  });

  it('refuses a visitor without a session cookie', async () => {
    withBackend(owner);
    jar.get.mockReturnValue(undefined);
    await expect(authorize('TENANT_ADMIN', 'services')).rejects.toThrow('NOT_FOUND');
  });
});

describe('management response parsing', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  it('parses rows and fills the missing lists', async () => {
    const rows = [{id: '1', values: {name: 'Haircut', price: 500, duration_minutes: 30, category: 'Hair'}}];
    withBackend(owner, {rows});
    await expect(readModule('TENANT_ADMIN', 'services')).resolves.toEqual({rows, metrics: [], events: []});
  });

  it('returns null for a response of the wrong shape', async () => {
    withBackend(owner, {rows: [{id: '', values: {}}]});
    await expect(readModule('TENANT_ADMIN', 'services')).resolves.toBeNull();
  });
});

describe('response shapes of the Phase 3 screens', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  const place = {name: 'Studio', address: '', phone: ''};
  const service = {name: 'Haircut', price: 500, duration_minutes: 30, category: 'Hair'};
  const hours = {day: 'Monday', start: '09:00', end: '18:00'};

  const read = (role: keyof typeof modules, slug: string, body: unknown) => {
    const mod = moduleFor(role, slug)!;
    stubBackend({SESSION_ENDPOINT: {body: {role, permissions: [mod.permission]}}, [mod.endpoint]: {body}});
    return readModule(role, slug);
  };
  const row = (values: object) => ({rows: [{id: '1', values}]});

  it.each([
    ['TENANT_ADMIN', 'salon', place],
    ['TENANT_ADMIN', 'branches', {...place, city: 'Chennai'}],
    ['TENANT_ADMIN', 'categories', {name: 'Hair', description: 'Cuts'}],
    ['TENANT_ADMIN', 'services', service],
    ['TENANT_ADMIN', 'services', {...service, category: null}],
    ['TENANT_ADMIN', 'services', {...service, category: ''}],
    ['TENANT_ADMIN', 'stylists', {name: 'Asha', email: 'asha@example.com', status: 'invited'}],
    ['TENANT_ADMIN', 'working-hours', hours],
    ['TENANT_ADMIN', 'holidays', {name: 'Pongal', date: '2027-01-15'}],
    ['STYLIST', 'availability', hours],
    ['STYLIST', 'profile', {name: 'Asha', phone: ''}],
  ] as const)('accepts %s %s with %o, keeping every value', async (role, slug, values) => {
    await expect(read(role, slug, row(values))).resolves.toMatchObject(row(values));
  });

  it.each([
    ['a null required string', 'TENANT_ADMIN', 'salon', {...place, phone: null}],
    ['a missing value', 'TENANT_ADMIN', 'salon', {name: 'Studio', address: ''}],
    ['a null description', 'TENANT_ADMIN', 'categories', {name: 'Hair', description: null}],
    ['a price sent as text', 'TENANT_ADMIN', 'services', {...service, price: '500.00'}],
    ['a duration sent as text', 'TENANT_ADMIN', 'services', {...service, duration_minutes: '30'}],
    ['a missing category', 'TENANT_ADMIN', 'services', {name: 'Haircut', price: 500, duration_minutes: 30}],
    ['a time with seconds', 'TENANT_ADMIN', 'working-hours', {...hours, start: '09:00:00'}],
    ['a date with a time', 'TENANT_ADMIN', 'holidays', {name: 'Pongal', date: '2027-01-15T00:00:00Z'}],
    ['a null name', 'STYLIST', 'profile', {name: null, phone: ''}],
  ] as const)('rejects %s', async (_label, role, slug, values) => {
    await expect(read(role, slug, row(values))).resolves.toBeNull();
  });

  it('accepts an empty list', async () => {
    await expect(read('TENANT_ADMIN', 'services', {rows: []})).resolves.toMatchObject({rows: []});
  });

  it.each([{}, {rows: null}, [], null])('rejects %j as a list response', async body => {
    await expect(read('TENANT_ADMIN', 'services', body)).resolves.toBeNull();
  });
});

describe('owner subscription screen', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  const permissions = ['tenant_admin.subscriptions.read'];
  const stubSubscription = (reply: {body: unknown; status?: number}) =>
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions}}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: reply});

  it('reads the one subscription row and its summary tiles', async () => {
    const rows = [{id: 's1', values: {plan_name: 'Starter', billing_interval: 'monthly', price: '999.00', subscription_status: 'active'}}];
    stubSubscription({body: {rows}});
    const data = await readModule('TENANT_ADMIN', 'subscriptions');
    expect(data?.rows).toEqual(rows);
    expect(data?.metrics.map((m) => m.label)).toEqual(['Plan', 'Price (\u20b9)', 'Billing', 'Status']);
  });

  it('shows an empty screen, not a failure, when the salon has no subscription yet (404)', async () => {
    stubSubscription({body: {}, status: 404});
    await expect(readModule('TENANT_ADMIN', 'subscriptions')).resolves.toEqual({rows: [], metrics: [], events: []});
  });

  it('still treats a server error as a failed load', async () => {
    stubSubscription({body: {}, status: 500});
    await expect(readModule('TENANT_ADMIN', 'subscriptions')).resolves.toBeNull();
  });
});

describe('owner lists as the real backend sends them', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  // The routes answer a bare array of flat rows, not {rows: [{id, values}]}.
  const readOwner = (slug: string, body: unknown) => {
    const mod = moduleFor('TENANT_ADMIN', slug)!;
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission]}}, [mod.endpoint]: {body}});
    return readModule('TENANT_ADMIN', slug);
  };

  it('keeps every appointment, each with its services as one text', async () => {
    const data = await readOwner('appointments', ownerAppointments);
    expect(data).not.toBeNull();
    expect(data?.rows.map(row => row.id)).toEqual(ownerAppointments.map(appointment => appointment.id));
    expect(data?.rows.map(row => row.values.services)).toEqual(['Haircut, Colour', 'Haircut']);
  });

  it('keeps the appointment of a deleted account, whose customer email is null', async () => {
    const data = await readOwner('appointments', ownerAppointments);
    expect(data?.rows[1].values).toMatchObject({customer_name: 'Deleted account', customer_email: null});
  });

  it('keeps every customer, also one who deleted the account and has no email', async () => {
    const data = await readOwner('customers', ownerCustomers);
    expect(data).not.toBeNull();
    expect(data?.rows.map(row => row.values.name)).toEqual(['Meena Raman', 'Deleted account']);
    expect(data?.rows.map(row => row.values.email)).toEqual(['meena@example.com', '']);
  });

  it.each([
    ['an email missing from the answer', {id: 'c1', name: 'Bob', appointment_count: 0, last_appointment_at: '2026-12-26T10:00:00+05:30'}],
    ['a null name', {...ownerCustomers[0], name: null}],
  ])('still rejects a customer row with %s', async (_label, customer) => {
    await expect(readOwner('customers', [customer])).resolves.toBeNull();
  });
});

describe('suspended salon notice', () => {
  const reply = (body: unknown, status = 200) => stubBackend({TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body, status}});
  const rows = (subscription_status: string) => ({rows: [{id: 't', values: {subscription_status}}]});

  it('is true only for a suspended salon', async () => {
    reply(rows('suspended'));
    await expect(salonSuspended('t')).resolves.toBe(true);
    reply(rows('active'));
    await expect(salonSuspended('t')).resolves.toBe(false);
  });

  it.each([['an error answer', {}, 500], ['an unexpected shape', {rows: []}, 200]])('shows no banner for %s', async (_label, body, status) => {
    reply(body, status);
    await expect(salonSuspended('t')).resolves.toBe(false);
  });
});

describe('suspended salon notice for a stylist', () => {
  it('is true only for a stylist whose session says the salon is suspended', () => {
    expect(stylistSalonSuspended({role: 'STYLIST', salon_status: 'suspended'})).toBe(true);
    expect(stylistSalonSuspended({role: 'STYLIST', salon_status: 'active'})).toBe(false);
    expect(stylistSalonSuspended({role: 'STYLIST', salon_status: null})).toBe(false);
    expect(stylistSalonSuspended({role: 'STYLIST'})).toBe(false);
  });

  it.each(['TENANT_ADMIN', 'CUSTOMER', 'SUPER_ADMIN'])('ignores the status on a %s session, which the backend never gives it to', role => {
    expect(stylistSalonSuspended({role, salon_status: 'suspended'})).toBe(false);
  });
});
