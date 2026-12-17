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
    expect(redirect).toHaveBeenCalledWith('/dashboard/tenants');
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

describe('token revocation (SEC-13)', () => {
  const backendWithLogout = (status = 200, login = 200) =>
    stubBackend({
      LOGIN_ENDPOINT: {body: {access_token: 'new-token', expires_in: 600}, status: login},
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true}},
      LOGOUT_ENDPOINT: {body: {}, status},
    });
  const calls = (fetchMock: ReturnType<typeof stubBackend>) =>
    (fetchMock.mock.calls as unknown as [URL, RequestInit][]).map(([url, init]) => [url.pathname.slice(1), new Headers(init.headers).get('Authorization')]);
  const unreachable = () => {
    backendWithLogout();
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('fetch failed'))));
  };

  beforeEach(() => {
    jar.get.mockReset().mockReturnValue({value: 'old-token'});
  });

  it('revokes the old token before signing in again', async () => {
    const fetchMock = backendWithLogout();
    await signIn('SUPER_ADMIN', entry, '', credentials('123456'));
    expect(calls(fetchMock).slice(0, 2)).toEqual([['LOGOUT_ENDPOINT', 'Bearer old-token'], ['LOGIN_ENDPOINT', null]]);
    expect(jar.set).toHaveBeenCalledWith('salon_admin_session', 'new-token', expect.anything());
  });

  it('accepts 401 as already revoked', async () => {
    backendWithLogout(401);
    await signIn('SUPER_ADMIN', entry, '', credentials('123456'));
    expect(jar.set).toHaveBeenCalledWith('salon_admin_session', 'new-token', expect.anything());
  });

  it('does not sign in, and keeps the old cookie, when the old token cannot be revoked', async () => {
    const fetchMock = backendWithLogout(500);
    await expect(signIn('SUPER_ADMIN', entry, '', credentials('123456'))).resolves.toBe('Could not end your previous session. Try again.');
    expect(calls(fetchMock).map(([endpoint]) => endpoint)).toEqual(['LOGOUT_ENDPOINT']);
    expect(jar.delete).not.toHaveBeenCalled();
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('drops the revoked cookie when the new sign-in fails', async () => {
    backendWithLogout(200, 401);
    await expect(signIn('SUPER_ADMIN', entry, '', credentials('123456'))).resolves.toBe('Sign in failed.');
    expect(jar.delete).toHaveBeenCalledWith('salon_admin_session');
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('calls no logout without an old session', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = backendWithLogout();
    await signIn('SUPER_ADMIN', entry, '', credentials('123456'));
    expect(calls(fetchMock).map(([endpoint]) => endpoint)).not.toContain('LOGOUT_ENDPOINT');
  });

  it('revokes nothing for input it refuses', async () => {
    const fetchMock = backendWithLogout();
    await expect(signIn('SUPER_ADMIN', entry, '', credentials())).resolves.toBe('Check your credentials.');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(jar.delete).not.toHaveBeenCalled();
  });

  it.each([200, 401])('ends a sign-out normally when the backend answers %i', async (status) => {
    const fetchMock = backendWithLogout(status);
    await signOut();
    expect(calls(fetchMock)).toEqual([['LOGOUT_ENDPOINT', 'Bearer old-token']]);
    expect(redirect).toHaveBeenCalledWith('/signed-out');
  });

  it.each([
    ['the backend refuses', () => void backendWithLogout(500)],
    ['the backend cannot be reached', unreachable],
  ])('reports a sign-out when %s, and still clears the cookie', async (_label, arrange) => {
    arrange();
    await signOut();
    expect(jar.delete).toHaveBeenCalledWith('salon_admin_session');
    expect(redirect).toHaveBeenCalledExactlyOnceWith('/signed-out/unconfirmed');
  });
});
