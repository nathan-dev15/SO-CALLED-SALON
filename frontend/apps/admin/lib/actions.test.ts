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
    ['non-ASCII digits', '١٢٣٤٥٦'],
    ['too many digits once spaces are removed', '12 34 56 78'],
  ])('refuses %s before calling the backend, and says what to type', async (_label, otp) => {
    const fetchMock = backendWith();
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, credentials(otp))).resolves.toMatchObject({message: 'Enter the 6-digit code from your authenticator app.'});
    expect(fetchMock).not.toHaveBeenCalled();
    expect(jar.set).not.toHaveBeenCalled();
  });

  // An authenticator app displays the code as "123 456", so a copied code arrives with a space in it.
  it.each([
    ['a space in the middle', '123 456'],
    ['spaces around it', '  123456 '],
  ])('accepts a code with %s', async (_label, otp) => {
    const fetchMock = backendWith();
    await signIn('SUPER_ADMIN', entry, {message: ''}, credentials(otp));
    expect(JSON.parse(String((fetchMock.mock.calls[0] as unknown as [URL, RequestInit])[1].body))).toMatchObject({otp: '123456'});
  });

  it.each([
    ['no email', {email: '', password: 'not-a-real-password', expected: 'Enter the email address of your administrator account.'}],
    ['no password', {email: 'admin@example.com', password: '', expected: 'Enter your password.'}],
  ])('names the field to fix when there is %s', async (_label, {email, password, expected}) => {
    const fetchMock = backendWith();
    const form = new FormData();
    form.set('email', email);
    form.set('password', password);
    form.set('otp', '123456');
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, form)).resolves.toMatchObject({message: expected});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('sends a six-digit code and issues the separate admin cookie', async () => {
    const fetchMock = backendWith();
    await signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'));
    expect(JSON.parse(String((fetchMock.mock.calls[0] as unknown as [URL, RequestInit])[1].body))).toMatchObject({otp: '123456', role: 'SUPER_ADMIN'});
    expect(jar.set).toHaveBeenCalledWith('salon_admin_session', 'test-token', expect.objectContaining({httpOnly: true, sameSite: 'strict'}));
    expect(redirect).toHaveBeenCalledWith('/dashboard/tenants');
  });

  it('refuses a session the backend did not mark as MFA verified', async () => {
    backendWith({role: 'SUPER_ADMIN'});
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'))).resolves.toMatchObject({message: 'Sign in failed.'});
    expect(jar.set).not.toHaveBeenCalled();
  });
});

describe('what the backend refused', () => {
  const refusal = (status: number, body: object, headers?: Record<string, string>) =>
    stubBackend({LOGIN_ENDPOINT: {body, status, headers}, SESSION_ENDPOINT: {body: {}}, LOGOUT_ENDPOINT: {body: {}}});
  const attempt = () => signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'));
  const unauthorized = {error: {code: 'unauthorized', message: 'Authentication failed', request_id: 'abc123'}};
  const limited = {error: {code: 'rate_limited', message: 'Too many requests', request_id: 'def456'}};

  it('tells a rate limit apart from a credential failure, and says how long to wait', async () => {
    refusal(429, limited, {'Retry-After': '38'});
    await expect(attempt()).resolves.toEqual({
      message: 'Too many sign-in attempts. Try again in 38 seconds.',
      reference: 'def456',
      retryAfter: 38,
    });
  });

  it('still names the rate limit when the server sends no Retry-After', async () => {
    refusal(429, limited);
    const result = await attempt();
    expect(result.message).toContain('Too many sign-in attempts');
    expect(result.retryAfter).toBeUndefined();
  });

  it.each([['90000'], ['0'], ['-5'], ['soon'], ['']])('ignores an unusable Retry-After of %o', async (value) => {
    refusal(429, limited, {'Retry-After': value});
    expect((await attempt()).retryAfter).toBeUndefined();
  });

  it('says an outage is not the operator’s fault', async () => {
    refusal(503, {error: {code: 'unavailable', message: 'Service unavailable', request_id: 'ghi789'}});
    const result = await attempt();
    expect(result.message).toContain('not a problem with your details');
    expect(result.reference).toBe('ghi789');
  });

  it('carries the reference through on a refused credential, without naming which factor failed', async () => {
    refusal(401, unauthorized);
    const result = await attempt();
    expect(result).toMatchObject({reference: 'abc123'});
    expect(result.message).toContain('Email, password or code');
    for (const leak of ['password was wrong', 'no such account', 'code expired', 'account']) {
      expect(result.message.toLowerCase()).not.toContain(leak);
    }
  });

  it('never shows the server’s own message', async () => {
    refusal(401, {error: {code: 'unauthorized', message: '<script>alert(1)</script>', request_id: 'x'}});
    expect((await attempt()).message).not.toContain('script');
  });

  it.each([
    ['a body that is not JSON at all', 'not json'],
    ['a body with no error object', {}],
    ['a code that is not an identifier', {error: {code: 'Not A Code!'}}],
    ['a reference that is not a token', {error: {code: 'unauthorized', request_id: '<img src=x>'}}],
  ])('survives %s and drops what it cannot trust', async (_label, body) => {
    refusal(401, body as object);
    const result = await attempt();
    expect(result.message).toContain('Email, password or code');
    expect(result.reference).toBeUndefined();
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
    await expect(signIn(role, value as string, {message: ''}, credentials('123456'))).resolves.toMatchObject({message: 'Sign in unavailable'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses a form that is not form data', async () => {
    const fetchMock = backendWith();
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, {} as FormData)).resolves.toMatchObject({message: 'Check your credentials.'});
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
    await signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'));
    expect(calls(fetchMock).slice(0, 2)).toEqual([['LOGOUT_ENDPOINT', 'Bearer old-token'], ['LOGIN_ENDPOINT', null]]);
    expect(jar.set).toHaveBeenCalledWith('salon_admin_session', 'new-token', expect.anything());
  });

  it('accepts 401 as already revoked', async () => {
    backendWithLogout(401);
    await signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'));
    expect(jar.set).toHaveBeenCalledWith('salon_admin_session', 'new-token', expect.anything());
  });

  it('does not sign in, and keeps the old cookie, when the old token cannot be revoked', async () => {
    const fetchMock = backendWithLogout(500);
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'))).resolves.toMatchObject({message: 'Could not end your previous session. Try again.'});
    expect(calls(fetchMock).map(([endpoint]) => endpoint)).toEqual(['LOGOUT_ENDPOINT']);
    expect(jar.delete).not.toHaveBeenCalled();
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('drops the revoked cookie when the new sign-in fails', async () => {
    backendWithLogout(200, 401);
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'))).resolves.toMatchObject({message: expect.stringContaining('was not accepted')});
    expect(jar.delete).toHaveBeenCalledWith('salon_admin_session');
    expect(jar.set).not.toHaveBeenCalled();
  });

  it('calls no logout without an old session', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = backendWithLogout();
    await signIn('SUPER_ADMIN', entry, {message: ''}, credentials('123456'));
    expect(calls(fetchMock).map(([endpoint]) => endpoint)).not.toContain('LOGOUT_ENDPOINT');
  });

  it('revokes nothing for input it refuses', async () => {
    const fetchMock = backendWithLogout();
    await expect(signIn('SUPER_ADMIN', entry, {message: ''}, credentials())).resolves.toMatchObject({message: 'Enter the 6-digit code from your authenticator app.'});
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
