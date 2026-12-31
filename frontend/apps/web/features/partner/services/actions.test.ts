import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../../test/stub-backend';
import {addService, saveService, setServiceActive} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
// `getSession` is cached for one render; here every test is its own.
vi.mock('react', async (original) => ({...(await original<object>()), cache: <T>(read: T) => read}));

const id = '33333333-3333-4333-8333-333333333333';
const service = {name: 'Cut', category: 'Haircut', price: '200', duration_minutes: '25', customer_group: 'men', stylist_ids: []};
const all = ['tenant_admin.services.read', 'tenant_admin.services.write'];

function answer(status: number, body: unknown = {}, permissions = all, role = 'TENANT_ADMIN') {
  return stubBackend({SESSION_ENDPOINT: {body: {role, permissions}}, TENANT_ADMIN_SERVICES_PATH: {status, body}});
}
const sent = (mock: ReturnType<typeof answer>) => (mock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({url: String(url), init})).filter(({url}) => url.includes('SERVICES')).map(({init}) => ({method: init.method, body: JSON.parse(String(init.body))}));

describe('service actions', () => {
  beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

  it('sends a new service with numbers, not text', async () => {
    const mock = answer(201);
    expect(await addService(service)).toEqual({ok: true, message: 'Service added.'});
    expect(sent(mock)).toEqual([{method: 'POST', body: {values: {...service, price: 200, duration_minutes: 25}}}]);
  });

  it('refuses unknown fields, bad ids and empty changes before the backend is asked', async () => {
    const mock = answer(200);
    expect((await addService({...service, tenant_id: id})).ok).toBe(false);
    expect((await addService({...service, name: ' '})).errors).toEqual({name: 'Enter the service name.'});
    expect((await saveService('../x', {price: 1})).ok).toBe(false);
    expect((await saveService(id, {})).ok).toBe(false);
    expect((await setServiceActive(id, 'yes')).ok).toBe(false);
    expect(sent(mock)).toEqual([]);
  });

  it.each([
    ['service_name_taken', 'You already have a service with this name.'],
    ['service_name_inactive', 'A deactivated service has this name. Activate that one instead.'],
  ])('marks the name for %s', async (code, text) => {
    answer(409, {error: {code}});
    expect((await addService(service)).errors).toEqual({name: text});
  });

  it('activates and deactivates through the same change', async () => {
    const mock = answer(200);
    expect((await setServiceActive(id, false)).message).toBe('Service deactivated.');
    expect(sent(mock)).toEqual([{method: 'PATCH', body: {id, values: {active: false}}}]);
  });

  it('keeps the form when the sign-in has expired', async () => {
    jar.get.mockReturnValue(undefined);
    answer(200);
    expect(await addService(service)).toEqual({ok: false, message: 'Your session has ended. Sign in again.'});
  });

  it('is not found without the write permission', async () => {
    answer(200, {}, ['tenant_admin.services.read']);
    await expect(addService(service)).rejects.toThrow('NOT_FOUND');
  });
});
