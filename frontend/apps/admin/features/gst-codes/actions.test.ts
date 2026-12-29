import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {createGstCode, deleteGstCode, editGstCode, setGstCodeActive} from './actions';
import type {ActionResult} from '@salon/ui';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const none: ActionResult = {ok: false, message: ''};
const ID = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
const data = (values: Record<string, string>) => {
  const form = new FormData();
  for (const [name, value] of Object.entries(values)) form.set(name, value);
  return form;
};
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.gst_codes.read', 'super_admin.gst_codes.write']};
const backendWith = (status = 200, session: object = admin, body: object | null = null) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_GST_CODES_PATH', '/api/v1/admin/gst-codes');
  const answerSession = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) =>
    new URL(String(input)).pathname === '/SESSION_ENDPOINT' ? answerSession(input) : new Response(body && JSON.stringify(body), {status}),
  );
  return fetchMock;
};
const writes = (fetchMock: ReturnType<typeof backendWith>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][])
    .filter(([url]) => url.pathname !== '/SESSION_ENDPOINT')
    .map(([url, init]) => ({method: init.method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : undefined}));

const full = {code: '999722', name: ' Facials ', description: ' skin ', rate: '5', used_for: 'salon_service', itc: 'no'};
const every = {
  create: () => createGstCode(none, data(full)),
  edit: () => editGstCode(ID, none, data(full)),
  retire: () => setGstCodeActive(ID, false, none),
  delete: () => deleteGstCode(ID, none),
};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe.each(Object.entries(every))('%s: access', (_name, call) => {
  it.each([
    ['without the write permission', {...admin, permissions: ['super_admin.gst_codes.read']}],
    ['without MFA', {...admin, mfa_verified: false}],
    ['for another role', {...admin, role: 'TENANT_ADMIN'}],
  ])('is refused %s', async (_label, session) => {
    const fetchMock = backendWith(200, session);
    await expect(call()).rejects.toThrow('NOT_FOUND');
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([404, 422, 429, 503])('reports status %i and does not reload the screen', async (status) => {
    backendWith(status);
    const result = await call();
    expect(result.ok).toBe(false);
    expect(result.message).not.toBe('');
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe('GST code writes', () => {
  it('create sends a trimmed POST, maps ITC to a boolean, keeps the description', async () => {
    const fetchMock = backendWith(201);
    await expect(every.create()).resolves.toMatchObject({ok: true, message: 'GST code added.'});
    expect(writes(fetchMock)).toEqual([
      {method: 'POST', path: '/api/v1/admin/gst-codes', body: {values: {code: '999722', name: 'Facials', description: 'skin', rate: '5', used_for: 'salon_service', itc_allowed: false}}},
    ]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('create omits an empty description and maps ITC yes to true', async () => {
    const fetchMock = backendWith(201);
    await createGstCode(none, data({...full, description: '', itc: 'yes'}));
    expect(writes(fetchMock)).toEqual([
      {method: 'POST', path: '/api/v1/admin/gst-codes', body: {values: {code: '999722', name: 'Facials', rate: '5', used_for: 'salon_service', itc_allowed: true}}},
    ]);
  });

  it('edit sends PATCH {id, values}', async () => {
    const fetchMock = backendWith();
    await expect(every.edit()).resolves.toMatchObject({ok: true, message: 'GST code updated.'});
    expect(writes(fetchMock)).toEqual([
      {method: 'PATCH', path: '/api/v1/admin/gst-codes', body: {id: ID, values: {code: '999722', name: 'Facials', description: 'skin', rate: '5', used_for: 'salon_service', itc_allowed: false}}},
    ]);
  });

  it.each([
    [false, 'GST code retired.'],
    [true, 'GST code restored.'],
  ])('setGstCodeActive(%s) sends PATCH {active}', async (active, message) => {
    const fetchMock = backendWith();
    await expect(setGstCodeActive(ID, active, none)).resolves.toEqual({ok: true, message});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/gst-codes', body: {id: ID, values: {active}}}]);
  });

  it('delete sends DELETE /{id}', async () => {
    const fetchMock = backendWith(204);
    await expect(every.delete()).resolves.toEqual({ok: true, message: 'GST code deleted.'});
    expect(writes(fetchMock)).toEqual([{method: 'DELETE', path: `/api/v1/admin/gst-codes/${ID}`, body: undefined}]);
  });

  it('surfaces the in-use refusal when a delete is a 409', async () => {
    backendWith(409);
    const result = await every.delete();
    expect(result.ok).toBe(false);
    expect(result.message).toMatch(/used by a category/i);
  });

  it('maps a 409 on create to the duplicate-code message', async () => {
    backendWith(409);
    const result = await every.create();
    expect(result.ok).toBe(false);
    expect(result.message).toMatch(/already exists/i);
  });

  const inUse = {error: {code: 'gst_code_in_use', message: 'x', request_id: 'r'}};
  it('says why a code in use cannot be retired', async () => {
    backendWith(409, admin, inUse);
    await expect(every.retire()).resolves.toEqual({ok: false, message: 'This code is used by a category. Choose another code for that category first.'});
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('tells an in-use refusal on edit apart from a duplicate number', async () => {
    backendWith(409, admin, inUse);
    expect((await every.edit()).message).toBe('This code is used by a category. Choose another code for that category first.');
    backendWith(409, admin, {error: {code: 'conflict', message: 'x', request_id: 'r'}});
    expect((await every.edit()).message).toMatch(/already exists/i);
  });

  it('refuses a non-UUID id before the backend', async () => {
    const fetchMock = backendWith();
    await expect(editGstCode('not-a-uuid', none, data(full))).resolves.toEqual({ok: false, message: 'Invalid request.'});
    await expect(deleteGstCode('../x', none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([
    {...full, code: '99972'},
    {...full, code: '9997223'},
    {...full, code: 'abcdef'},
    {...full, rate: '101'},
    {...full, rate: 'x'},
    {...full, used_for: 'other'},
    {...full, itc: 'maybe'},
    {...full, name: ''},
  ])('refuses bad input %j before the backend', async (values) => {
    const fetchMock = backendWith();
    const result = await createGstCode(none, data(values));
    expect(result.ok).toBe(false);
    expect(writes(fetchMock)).toEqual([]);
  });
});
