import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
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
