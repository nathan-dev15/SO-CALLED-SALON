import {describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {requestPasswordReset, setNewPassword, type AccountState} from './account-actions';

vi.mock('next/headers', () => ({headers: async () => new Headers()}));

const TOKEN = `${'a'.repeat(40)}-_9`;
const PASSWORD = 'a-test-only-password';
const idle: AccountState = {status: 'idle', message: ''};

const data = (values: Record<string, string>) => {
  const form = new FormData();
  for (const [name, value] of Object.entries(values)) form.set(name, value);
  return form;
};
const passwordForm = (changes: Record<string, string> = {}) => data({token: TOKEN, password: PASSWORD, confirm: PASSWORD, ...changes});
const backendReplies = (status: number, body: object = {}) =>
  stubBackend(
    Object.fromEntries(['PASSWORD_FORGOT_ENDPOINT', 'PASSWORD_RESET_ENDPOINT', 'INVITATION_ACCEPT_ENDPOINT'].map((name) => [name, {status, body}])),
  );
const sent = (fetchMock: ReturnType<typeof stubBackend>) => {
  const [url, init] = fetchMock.mock.lastCall as unknown as [URL, RequestInit];
  return {path: url.pathname, url: url.href, method: init.method, body: JSON.parse(String(init.body))};
};

describe('forgot password', () => {
  it('posts the address and reports it done', async () => {
    const fetchMock = backendReplies(202, {accepted: true});
    await expect(requestPasswordReset(idle, data({email: 'someone@example.test'}))).resolves.toEqual({status: 'done', message: ''});
    expect(sent(fetchMock)).toMatchObject({path: '/PASSWORD_FORGOT_ENDPOINT', method: 'POST', body: {email: 'someone@example.test'}});
  });

  it.each(['', 'not-an-address', `${'a'.repeat(250)}@example.test`])('refuses the address "%s" without calling the backend', async (email) => {
    const fetchMock = backendReplies(202);
    await expect(requestPasswordReset(idle, data({email}))).resolves.toMatchObject({message: 'Enter a valid email address.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    [429, /Too many attempts/],
    [422, /unavailable/],
    [503, /unavailable/],
  ])('reports status %i', async (status, message) => {
    backendReplies(status);
    const result = await requestPasswordReset(idle, data({email: 'someone@example.test'}));
    expect(result.status).toBe('error');
    expect(result.message).toMatch(message);
  });

  it('reports a backend that cannot be reached', async () => {
    backendReplies(202).mockRejectedValue(new Error('offline'));
    await expect(requestPasswordReset(idle, data({email: 'someone@example.test'}))).resolves.toMatchObject({status: 'error'});
  });
});

describe.each([
  ['reset', 'PASSWORD_RESET_ENDPOINT'],
  ['invitation', 'INVITATION_ACCEPT_ENDPOINT'],
] as const)('set a new password (%s)', (kind, endpoint) => {
  const call = (form = passwordForm()) => setNewPassword(kind, idle, form);

  it('sends the token and password in the body, never in the address', async () => {
    const fetchMock = backendReplies(200);
    await expect(call()).resolves.toEqual({status: 'done', message: ''});
    expect(sent(fetchMock)).toMatchObject({path: `/${endpoint}`, method: 'POST', body: {token: TOKEN, password: PASSWORD}});
    expect(sent(fetchMock).url).not.toContain(TOKEN);
  });

  it.each(['', 'short', 'a'.repeat(44), `${'a'.repeat(42)}=`])('treats the token "%s" as an invalid link without calling the backend', async (token) => {
    const fetchMock = backendReplies(200);
    await expect(call(passwordForm({token}))).resolves.toMatchObject({status: 'invalid_link'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([12, 128])('accepts a password of %i characters', async (length) => {
    backendReplies(200);
    const password = 'p'.repeat(length);
    await expect(call(passwordForm({password, confirm: password}))).resolves.toMatchObject({status: 'done'});
  });

  it.each([
    ['of 11 characters', 'p'.repeat(11)],
    ['of 129 characters', 'p'.repeat(129)],
    ['of 6 characters that take 12 UTF-16 units', '\u{1F600}'.repeat(6)],
  ])('refuses a password %s', async (_label, password) => {
    const fetchMock = backendReplies(200);
    await expect(call(passwordForm({password, confirm: password}))).resolves.toMatchObject({message: 'Use a password of 12 to 128 characters.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses passwords that differ', async () => {
    const fetchMock = backendReplies(200);
    await expect(call(passwordForm({confirm: `${PASSWORD}x`}))).resolves.toMatchObject({message: 'The passwords do not match.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('tells a bad link from a refused password, both 422', async () => {
    backendReplies(422, {error: {code: 'invalid_link'}});
    await expect(call()).resolves.toMatchObject({status: 'invalid_link'});
    backendReplies(422, {error: {code: 'validation_error'}});
    await expect(call()).resolves.toMatchObject({status: 'error', message: 'The password was not accepted. Choose another one.'});
  });

  it.each([
    [429, /Too many attempts/],
    [500, /unavailable/],
  ])('reports status %i', async (status, message) => {
    backendReplies(status);
    expect((await call()).message).toMatch(message);
  });

  it('reports a backend that cannot be reached', async () => {
    backendReplies(200).mockRejectedValue(new Error('offline'));
    await expect(call()).resolves.toMatchObject({status: 'error'});
  });

  it('writes nothing to the console', async () => {
    const spies = (['log', 'info', 'warn', 'error', 'debug'] as const).map((level) => vi.spyOn(console, level));
    backendReplies(500);
    await call();
    for (const spy of spies) expect(spy).not.toHaveBeenCalled();
  });
});

describe('set a new password, other answers', () => {
  it('explains 409 for an invitation only', async () => {
    backendReplies(409);
    expect((await setNewPassword('invitation', idle, passwordForm())).message).toMatch(/another salon/);
    expect((await setNewPassword('reset', idle, passwordForm())).message).toMatch(/unavailable/);
  });

  it('refuses an unknown kind', async () => {
    const fetchMock = backendReplies(200);
    await expect(setNewPassword('other' as 'reset', idle, passwordForm())).resolves.toMatchObject({message: 'Invalid request.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
