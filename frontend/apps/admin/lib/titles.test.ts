import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {screenTitle} from './titles';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));

const signedIn = (session: object) => {
  jar.get.mockReturnValue({value: 'test-token'});
  stubBackend({SESSION_ENDPOINT: {body: session}});
};
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.users.read', 'super_admin.dashboard.read']};

describe('admin page titles', () => {
  beforeEach(() => jar.get.mockReturnValue(undefined));

  it('names a screen to the Super Admin', async () => {
    signedIn(admin);
    await expect(screenTitle('users')()).resolves.toEqual({title: 'Users'});
  });

  it.each([
    ['a visitor', undefined],
    ['a session without the second factor', {...admin, mfa_verified: false}],
    ['another role', {...admin, role: 'TENANT_ADMIN'}],
    ['a missing permission', {...admin, permissions: []}],
  ])('gives no name to %s', async (_who, session) => {
    if (session) signedIn(session);
    await expect(screenTitle('users')()).resolves.toEqual({});
  });

  it('gives no name to the unreleased Overview', async () => {
    signedIn(admin);
    await expect(screenTitle('dashboard')()).resolves.toEqual({});
  });
});
