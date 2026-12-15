import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {mutate} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const plan = () => {
  const form = new FormData();
  form.set('name', 'Starter');
  form.set('price', '999');
  form.set('billing_interval', 'month');
  return form;
};

const session = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.plans.write']};
const backendWith = (reply: object = session) =>
  stubBackend({SESSION_ENDPOINT: {body: reply}, SUPER_ADMIN_PLANS_PATH: {body: {}}});

/** Arguments arrive from the browser, so their declared types are not guaranteed. */
const call = (role: unknown, slug: unknown, id: unknown, form: unknown = plan()) =>
  mutate(role as string, slug as string, id as string | undefined, '', form as FormData);

type Call = [URL, RequestInit];

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('admin management action arguments', () => {
  it.each([
    ['an object id', 'SUPER_ADMIN', 'plans', {id: 'plan-1'}],
    ['an array id', 'SUPER_ADMIN', 'plans', ['plan-1']],
    ['a null id', 'SUPER_ADMIN', 'plans', null],
    ['an empty id', 'SUPER_ADMIN', 'plans', ''],
    ['an id with a path', 'SUPER_ADMIN', 'plans', '../tenants/1'],
    ['an id over 64 characters', 'SUPER_ADMIN', 'plans', 'a'.repeat(65)],
    ['an unknown screen', 'SUPER_ADMIN', 'secrets', undefined],
    ['the unreleased overview', 'SUPER_ADMIN', 'dashboard', undefined],
    ['an inherited property as the screen', 'SUPER_ADMIN', 'constructor', undefined],
    ['an array as the screen', 'SUPER_ADMIN', ['plans'], undefined],
    ['a role this app does not have', 'TENANT_ADMIN', 'services', undefined],
    ['an inherited property as the role', 'constructor', 'name', undefined],
    ['an array as the role', ['SUPER_ADMIN'], 'plans', undefined],
  ])('refuses %s without calling the backend', async (_label, role, slug, id) => {
    const fetchMock = backendWith();
    await expect(call(role, slug, id)).resolves.toBe('Invalid request.');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('refuses a form that is not form data', async () => {
    const fetchMock = backendWith();
    await expect(call('SUPER_ADMIN', 'plans', undefined, {name: 'x'})).resolves.toBe('Invalid request.');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses a role that does not match the session', async () => {
    const fetchMock = backendWith({role: 'TENANT_ADMIN', permissions: ['super_admin.plans.write']});
    await expect(call('SUPER_ADMIN', 'plans', undefined)).rejects.toThrow('NOT_FOUND');
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('creates a record when no id is given', async () => {
    const fetchMock = backendWith();
    await expect(call('SUPER_ADMIN', 'plans', undefined)).resolves.toBe('Saved.');
    const init = (fetchMock.mock.calls[1] as unknown as Call)[1];
    expect(init.method).toBe('POST');
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it.each(['plan-1', 'A_b-9', 'a'.repeat(64), '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a'])('updates the record %s', async (id) => {
    const fetchMock = backendWith();
    await expect(call('SUPER_ADMIN', 'plans', id)).resolves.toBe('Saved.');
    const init = (fetchMock.mock.calls[1] as unknown as Call)[1];
    expect(init.method).toBe('PATCH');
    expect(JSON.parse(String(init.body))).toMatchObject({id});
  });
});
