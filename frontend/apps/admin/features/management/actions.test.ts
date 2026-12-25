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
  form.set('billing_interval', 'monthly');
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

describe('plan billing interval', () => {
  // The API takes only "monthly" or "yearly" (backend/app/modules/billing/schemas.py); anything else is a 422.
  const planWith = (billing_interval: string) => {
    const form = plan();
    form.set('billing_interval', billing_interval);
    return form;
  };

  it.each(['monthly', 'yearly'])('sends %s to the backend', async (interval) => {
    const fetchMock = backendWith();
    await expect(call('SUPER_ADMIN', 'plans', undefined, planWith(interval))).resolves.toBe('Saved.');
    const init = (fetchMock.mock.calls[1] as unknown as Call)[1];
    expect(JSON.parse(String(init.body))).toEqual({values: {name: 'Starter', price: 999, billing_interval: interval}});
  });

  it.each(['month', 'Monthly', 'weekly', ' monthly', 'yearly '])('refuses %j before the backend', async (interval) => {
    const fetchMock = backendWith();
    await expect(call('SUPER_ADMIN', 'plans', undefined, planWith(interval))).resolves.toBe('Invalid choice.');
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('still asks for a value when none is chosen', async () => {
    const fetchMock = backendWith();
    await expect(call('SUPER_ADMIN', 'plans', undefined, planWith(''))).resolves.toBe('Check all fields.');
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});

describe('settings and subscriptions (Sprint 6)', () => {
  const formOf = (values: Record<string, string>) => {
    const form = new FormData();
    for (const [name, value] of Object.entries(values)) form.set(name, value);
    return form;
  };
  const backendFor = (slug: 'settings' | 'subscriptions') =>
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: [`super_admin.${slug}.write`]}},
      SUPER_ADMIN_SETTINGS_PATH: {body: {}},
      SUPER_ADMIN_SUBSCRIPTIONS_PATH: {body: {}},
    });
  const sent = (fetchMock: ReturnType<typeof backendFor>) => {
    const [url, init] = fetchMock.mock.calls[1] as unknown as Call;
    return {path: url.pathname.slice(1), method: init.method, body: JSON.parse(String(init.body))};
  };

  it('patches the one settings row called platform with whole numbers', async () => {
    const fetchMock = backendFor('settings');
    await expect(call('SUPER_ADMIN', 'settings', 'platform', formOf({booking_hold_minutes: '15', max_sessions: '5'}))).resolves.toBe('Saved.');
    expect(sent(fetchMock)).toEqual({path: 'SUPER_ADMIN_SETTINGS_PATH', method: 'PATCH', body: {id: 'platform', values: {booking_hold_minutes: 15, max_sessions: 5}}});
  });

  it.each([['1.5', '5'], ['0', '5'], ['15', '0'], ['x', '5'], ['61', '5'], ['15', '21'], ['120', '5'], ['15', '50']])('refuses settings %s / %s before the backend', async (hold, sessions) => {
    const fetchMock = backendFor('settings');
    const result = await call('SUPER_ADMIN', 'settings', 'platform', formOf({booking_hold_minutes: hold, max_sessions: sessions}));
    expect(result).toBe('Invalid number.');
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('accepts the documented maxima 60 and 20 at the boundary', async () => {
    const fetchMock = backendFor('settings');
    await expect(call('SUPER_ADMIN', 'settings', 'platform', formOf({booking_hold_minutes: '60', max_sessions: '20'}))).resolves.toBe('Saved.');
    expect(sent(fetchMock)).toEqual({path: 'SUPER_ADMIN_SETTINGS_PATH', method: 'PATCH', body: {id: 'platform', values: {booking_hold_minutes: 60, max_sessions: 20}}});
  });

  it('assigns a plan with POST {values: {tenant_id, plan_id}}', async () => {
    const fetchMock = backendFor('subscriptions');
    const values = {tenant_id: '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a', plan_id: '4a2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3b'};
    await expect(call('SUPER_ADMIN', 'subscriptions', undefined, formOf(values))).resolves.toBe('Saved.');
    expect(sent(fetchMock)).toMatchObject({path: 'SUPER_ADMIN_SUBSCRIPTIONS_PATH', method: 'POST', body: {values}});
  });

  it('refuses an identifier that is not a UUID', async () => {
    const fetchMock = backendFor('subscriptions');
    await expect(call('SUPER_ADMIN', 'subscriptions', undefined, formOf({tenant_id: 'nope', plan_id: 'nope'}))).resolves.toBe('Invalid identifier.');
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});
