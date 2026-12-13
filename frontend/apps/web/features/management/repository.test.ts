import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {authorize, readModule} from './repository';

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
    const rows = [{id: '1', values: {name: 'Haircut', price: 500}}];
    withBackend(owner, {rows});
    await expect(readModule('TENANT_ADMIN', 'services')).resolves.toEqual({rows, metrics: [], events: []});
  });

  it('returns null for a response of the wrong shape', async () => {
    withBackend(owner, {rows: [{id: '', values: {}}]});
    await expect(readModule('TENANT_ADMIN', 'services')).resolves.toBeNull();
  });
});
