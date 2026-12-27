import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {changeTemporaryPassword} from './account-actions';
import {signIn} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn(), set: vi.fn(), delete: vi.fn()}));
const redirect = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect}));

const initial = {status: 'idle' as const, message: ''};
const form = (values: Record<string, string>) => {
  const data = new FormData();
  for (const [key, value] of Object.entries(values)) data.set(key, value);
  return data;
};
const good = {current_password: 'example-temporary-one', password: 'example-new-password', confirm: 'example-new-password'};
const owner = {role: 'TENANT_ADMIN', permissions: [], must_change_password: true};

beforeEach(() => {
  jar.get.mockReset().mockReturnValue({value: 'token'});
  jar.delete.mockReset();
  redirect.mockReset();
});

describe('a temporary password', () => {
  it('sends the owner to set their own after sign-in', async () => {
    jar.get.mockReturnValue(undefined);
    stubBackend({LOGIN_ENDPOINT: {body: {access_token: 't', expires_in: 3600}}, SESSION_ENDPOINT: {body: owner}});
    await signIn('TENANT_ADMIN', '', '', form({email: 'o@example.test', password: 'example-temporary-one'}));
    expect(redirect).toHaveBeenCalledWith('/password/change');
  });

  it('refuses two different new passwords without calling the backend', async () => {
    const mock = stubBackend({});
    const state = await changeTemporaryPassword(initial, form({...good, confirm: 'another-pass-000'}));
    expect(state.message).toBe('The passwords do not match.');
    expect(mock).not.toHaveBeenCalled();
  });

  it('signs out after the change', async () => {
    const mock = stubBackend({SESSION_ENDPOINT: {body: owner}, PASSWORD_CHANGE_ENDPOINT: {body: {}}});
    await changeTemporaryPassword(initial, form(good));
    const [, init] = (mock.mock.calls as unknown as [URL, RequestInit][]).find(([url]) => String(url).includes('PASSWORD_CHANGE_ENDPOINT'))!;
    expect(JSON.parse(String(init.body))).toEqual({current_password: good.current_password, new_password: good.password});
    expect(jar.delete).toHaveBeenCalledWith('salon_session');
    expect(redirect).toHaveBeenCalledWith('/partner/login?changed=1');
  });

  it.each([['wrong_credentials', 'The temporary password is not correct.'], ['same_password', 'Choose a password different from the temporary one.']])('explains %s and stays signed in', async (code, message) => {
    stubBackend({SESSION_ENDPOINT: {body: owner}, PASSWORD_CHANGE_ENDPOINT: {body: {error: {code}}, status: 422}});
    expect((await changeTemporaryPassword(initial, form(good))).message).toBe(message);
    expect(jar.delete).not.toHaveBeenCalled();
  });
});
