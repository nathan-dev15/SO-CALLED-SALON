import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {signIn} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn(), set: vi.fn(), delete: vi.fn()}));
const redirect = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect}));

const form = new FormData();
form.set('email', 'owner@example.com');
form.set('password', 'not-a-real-password');

const backendAsRole = (role: string) =>
  stubBackend({
    LOGIN_ENDPOINT: {body: {access_token: 'test-token', expires_in: 600}},
    SESSION_ENDPOINT: {body: {role}},
  });

describe('web sign-in role checks', () => {
  beforeEach(() => {
    backendAsRole('TENANT_ADMIN');
  });

  it('refuses the super admin role before calling the backend', async () => {
    const fetchMock = backendAsRole('SUPER_ADMIN');
    await expect(signIn('SUPER_ADMIN', '', '', form)).resolves.toBe('Sign in unavailable');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses an account whose role differs from the page role', async () => {
    await expect(signIn('STYLIST', '', '', form)).resolves.toBe('Sign in failed.');
    expect(jar.set).not.toHaveBeenCalled();
    expect(redirect).not.toHaveBeenCalled();
  });

  it('issues a session cookie when the roles match', async () => {
    await signIn('TENANT_ADMIN', '', '', form);
    expect(jar.set).toHaveBeenCalledWith('salon_session', 'test-token', expect.objectContaining({httpOnly: true}));
    expect(redirect).toHaveBeenCalledWith('/partner/dashboard');
  });
});

describe('web sign-in with an argument that is not a form', () => {
  it.each([
    ['nothing', undefined],
    ['null', null],
    ['a string', 'owner@example.com'],
    ['a plain object', {email: 'owner@example.com', password: 'not-a-real-password'}],
    ['a lookalike with its own get', {get: (key: string) => form.get(key)}],
  ])('rejects %s as invalid input, without a backend call', async (_name, argument) => {
    const fetchMock = backendAsRole('TENANT_ADMIN');
    await expect(signIn('TENANT_ADMIN', '', '', argument as unknown as FormData)).resolves.toBe('Check your credentials.');
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
