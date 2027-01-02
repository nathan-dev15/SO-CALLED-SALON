import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {signIn, signOut} from './actions';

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
    expect(redirect).toHaveBeenCalledWith('/partner/salon');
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

describe('token revocation (SEC-13)', () => {
  const backendWithLogout = (status = 200, login = 200) =>
    stubBackend({
      LOGIN_ENDPOINT: {body: {access_token: 'new-token', expires_in: 600}, status: login},
      SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}},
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
    await signIn('CUSTOMER', '', '', form);
    expect(calls(fetchMock).slice(0, 2)).toEqual([['LOGOUT_ENDPOINT', 'Bearer old-token'], ['LOGIN_ENDPOINT', null]]);
    expect(jar.set).toHaveBeenCalledWith('salon_session', 'new-token', expect.anything());
  });

  it('accepts 401 as already revoked', async () => {
    backendWithLogout(401);
    await signIn('CUSTOMER', '', '', form);
    expect(jar.set).toHaveBeenCalledWith('salon_session', 'new-token', expect.anything());
  });

  it('does not sign in, and keeps the old cookie, when the old token cannot be revoked', async () => {
    const fetchMock = backendWithLogout(500);
    await expect(signIn('CUSTOMER', '', '', form)).resolves.toBe('Could not end your previous session. Try again.');
    expect(calls(fetchMock).map(([endpoint]) => endpoint)).toEqual(['LOGOUT_ENDPOINT']);
    expect(jar.delete).not.toHaveBeenCalled();
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('drops the revoked cookie when the new sign-in fails', async () => {
    backendWithLogout(200, 401);
    await expect(signIn('CUSTOMER', '', '', form)).resolves.toBe('Sign in failed.');
    expect(jar.delete).toHaveBeenCalledWith('salon_session');
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('calls no logout without an old session', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = backendWithLogout();
    await signIn('CUSTOMER', '', '', form);
    expect(calls(fetchMock).map(([endpoint]) => endpoint)).not.toContain('LOGOUT_ENDPOINT');
  });

  it('revokes nothing for input it refuses', async () => {
    const fetchMock = backendWithLogout();
    await expect(signIn('CUSTOMER', '', '', new FormData())).resolves.toBe('Check your credentials.');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(jar.delete).not.toHaveBeenCalled();
  });

  it.each([200, 401])('ends a sign-out normally when the backend answers %i', async (status) => {
    const fetchMock = backendWithLogout(status);
    await signOut();
    expect(calls(fetchMock)).toEqual([['LOGOUT_ENDPOINT', 'Bearer old-token']]);
    expect(redirect).toHaveBeenCalledWith('/');
  });

  it.each([
    ['the backend refuses', () => void backendWithLogout(500)],
    ['the backend cannot be reached', unreachable],
  ])('reports a sign-out when %s, and still clears the cookie', async (_label, arrange) => {
    arrange();
    await signOut();
    expect(jar.delete).toHaveBeenCalledWith('salon_session');
    expect(redirect).toHaveBeenCalledExactlyOnceWith('/login/sign-out-unconfirmed');
  });
});

describe('branch sign-in on the owner page', () => {
  const branchForm = new FormData();
  branchForm.set('email', 'adyar.desk');
  branchForm.set('password', 'not-a-real-password');

  beforeEach(() => jar.get.mockReturnValue(undefined));

  it('signs a value without @ in as a branch and opens its branch page', async () => {
    const fetchMock = backendAsRole('BRANCH');
    await signIn('TENANT_ADMIN', '', '', branchForm);
    expect(String((fetchMock.mock.calls[0] as unknown as [URL, RequestInit])[1].body)).toContain('"role":"BRANCH"');
    expect(redirect).toHaveBeenCalledWith('/partner/branches');
  });

  it('refuses a User ID on the other sign-in pages', async () => {
    const fetchMock = backendAsRole('BRANCH');
    await expect(signIn('STYLIST', '', '', branchForm)).resolves.toBe('Check your credentials.');
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
