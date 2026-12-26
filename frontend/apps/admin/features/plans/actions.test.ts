import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {savePlan} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => { throw new Error('NOT_FOUND'); }}));

const ID = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
const initial = {ok: false, message: ''};
const form = (values: Record<string, string> = {}) => {
  const data = new FormData();
  for (const [key, value] of Object.entries({name: 'Pro', description: '', price: '1499', billing_interval: 'half_yearly', ...values})) data.set(key, value);
  return data;
};
const backendWith = (permissions = ['super_admin.plans.read', 'super_admin.plans.write']) =>
  stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}}, SUPER_ADMIN_PLANS_PATH: {body: {rows: []}}});
const sent = (fetchMock: ReturnType<typeof backendWith>) => fetchMock.mock.calls[1] as unknown as [URL, RequestInit];

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('savePlan', () => {
  it('adds a plan, description and term included', async () => {
    const fetchMock = backendWith();
    await expect(savePlan(undefined, initial, form())).resolves.toEqual({ok: true, message: 'Plan added.'});
    const init = sent(fetchMock)[1];
    expect(init.method).toBe('POST');
    expect(JSON.parse(String(init.body))).toEqual({values: {name: 'Pro', description: '', price: '1499', billing_interval: 'half_yearly'}});
  });

  it('retires a plan on edit', async () => {
    const fetchMock = backendWith();
    await expect(savePlan(ID, initial, form({active: 'false'}))).resolves.toEqual({ok: true, message: 'Plan saved.'});
    const init = sent(fetchMock)[1];
    expect(init.method).toBe('PATCH');
    expect(JSON.parse(String(init.body))).toMatchObject({id: ID, values: {active: false}});
  });

  it.each<Record<string, string>>([{price: '-1'}, {price: 'abc'}, {billing_interval: 'weekly'}, {name: ' '}])('refuses %j before the backend', async (values) => {
    const fetchMock = backendWith();
    expect((await savePlan(undefined, initial, form(values))).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('refuses an admin who may only read plans', async () => {
    backendWith(['super_admin.plans.read']);
    await expect(savePlan(undefined, initial, form())).rejects.toThrow('NOT_FOUND');
  });
});
