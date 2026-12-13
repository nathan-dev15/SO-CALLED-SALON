import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {signIn, signOut} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn(), set: vi.fn(), delete: vi.fn()}));
const redirect = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect}));

const entry = 'a1'.repeat(32);

const credentials = (otp?: string) => {
  const form = new FormData();
  form.set('email', 'admin@example.com');
  form.set('password', 'not-a-real-password');
  if (otp !== undefined) form.set('otp', otp);
  return form;
};

const backendWith = (session: object = {role: 'SUPER_ADMIN', mfa_verified: true}) =>
  stubBackend({
    LOGIN_ENDPOINT: {body: {access_token: 'test-token', expires_in: 600}},
    SESSION_ENDPOINT: {body: session},
    LOGOUT_ENDPOINT: {body: {}},
  });

beforeEach(() => {
  vi.stubEnv('ADMIN_ENTRY_TOKEN', entry);
});

describe('admin sign-in one-time code', () => {
  it.each([
    ['no code', undefined],
    ['an empty code', ''],
    ['five digits', '12345'],
    ['seven digits', '1234567'],
    ['letters', 'abcdef'],
    ['a spaced code', '123 456'],
    ['non-ASCII digits', '١٢٣٤٥٦'],
  ])('refuses %s before calling the backend', async (_label, otp) => {
    const fetchMock = backendWith();
    await expect(signIn('SUPER_ADMIN', entry, '', credentials(otp))).resolves.toBe('Check your credentials.');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('sends a six-digit code and issues the separate admin cookie', async () => {
    const fetchMock = backendWith();
    await signIn('SUPER_ADMIN', entry, '', credentials('123456'));
    expect(JSON.parse(String((fetchMock.mock.calls[0] as unknown as [URL, RequestInit])[1].body))).toMatchObject({otp: '123456', role: 'SUPER_ADMIN'});
    expect(jar.set).toHaveBeenCalledWith('salon_admin_session', 'test-token', expect.objectContaining({httpOnly: true, sameSite: 'strict'}));
    expect(redirect).toHaveBeenCalledWith('/dashboard');
  });

  it('refuses a session the backend did not mark as MFA verified', async () => {
    backendWith({role: 'SUPER_ADMIN'});
    await expect(signIn('SUPER_ADMIN', entry, '', credentials('123456'))).resolves.toBe('Sign in failed.');
    expect(jar.set).not.toHaveBeenCalled();
  });
});

describe('admin sign-in arguments', () => {
  it.each([
    ['an entry wrapped in an array', 'SUPER_ADMIN', [entry]],
    ['an object entry', 'SUPER_ADMIN', {}],
    ['a missing entry', 'SUPER_ADMIN', undefined],
    ['another role', 'TENANT_ADMIN', entry],
  ])('refuses %s', async (_label, role, value) => {
    const fetchMock = backendWith();
    await expect(signIn(role, value as string, '', credentials('123456'))).resolves.toBe('Sign in unavailable');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses a form that is not form data', async () => {
    const fetchMock = backendWith();
    await expect(signIn('SUPER_ADMIN', entry, '', {} as FormData)).resolves.toBe('Check your credentials.');
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe('admin sign-out', () => {
  it('clears the cookie, revokes the token and lands on the signed-out page', async () => {
    const fetchMock = backendWith();
    jar.get.mockReturnValue({value: 'test-token'});
    await signOut();
    expect(jar.delete).toHaveBeenCalledWith('salon_admin_session');
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(redirect).toHaveBeenCalledWith('/signed-out');
  });
});
