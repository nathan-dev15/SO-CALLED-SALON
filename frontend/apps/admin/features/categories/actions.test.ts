import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {createCategory, renameCategory, setCategoryActive} from './actions';
import type {ActionResult} from '@salon/ui';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar}));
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
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.categories.read', 'super_admin.categories.write']};
const backendWith = (status = 200, session: object = admin) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_CATEGORIES_PATH', '/api/v1/admin/categories');
  const answerSession = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) =>
    new URL(String(input)).pathname === '/SESSION_ENDPOINT' ? answerSession(input) : Response.json({rows: []}, {status}),
  );
  return fetchMock;
};
const writes = (fetchMock: ReturnType<typeof backendWith>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][])
    .filter(([url]) => url.pathname !== '/SESSION_ENDPOINT')
    .map(([url, init]) => ({method: init.method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : undefined}));

const every = {
  create: () => createCategory(none, data({name: ' Hair ', description: ' cuts '})),
  rename: () => renameCategory(ID, none, data({name: 'Hair', description: 'cuts'})),
  retire: () => setCategoryActive(ID, false, none),
};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe.each(Object.entries(every))('%s category: access', (_name, call) => {
  it.each([
    ['without the write permission', {...admin, permissions: ['super_admin.categories.read']}],
    ['without MFA', {...admin, mfa_verified: false}],
    ['for another role', {...admin, role: 'TENANT_ADMIN'}],
  ])('is refused %s', async (_label, session) => {
    const fetchMock = backendWith(200, session);
    await expect(call()).rejects.toThrow('NOT_FOUND');
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([404, 409, 422, 429, 503])('reports status %i and does not reload the screen', async (status) => {
    backendWith(status);
    const result = await call();
    expect(result.ok).toBe(false);
    expect(result.message).not.toBe('');
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe('category writes', () => {
  it('create sends trimmed name and description', async () => {
    const fetchMock = backendWith(201);
    await expect(every.create()).resolves.toMatchObject({ok: true, message: 'Category created.'});
    expect(writes(fetchMock)).toEqual([{method: 'POST', path: '/api/v1/admin/categories', body: {values: {name: 'Hair', description: 'cuts'}}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('create omits an empty description', async () => {
    const fetchMock = backendWith(201);
    await createCategory(none, data({name: 'Hair', description: ''}));
    expect(writes(fetchMock)).toEqual([{method: 'POST', path: '/api/v1/admin/categories', body: {values: {name: 'Hair'}}}]);
  });

  it('rename sends PATCH {id, values}', async () => {
    const fetchMock = backendWith();
    await expect(every.rename()).resolves.toMatchObject({ok: true, message: 'Category saved.'});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/categories', body: {id: ID, values: {name: 'Hair', description: 'cuts'}}}]);
  });

  it.each([
    [false, 'Category retired.'],
    [true, 'Category restored.'],
  ])('setCategoryActive(%s) sends PATCH {active}', async (active, message) => {
    const fetchMock = backendWith();
    await expect(setCategoryActive(ID, active, none)).resolves.toEqual({ok: true, message});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/categories', body: {id: ID, values: {active}}}]);
  });

  it('refuses a non-UUID id before the backend', async () => {
    const fetchMock = backendWith();
    await expect(renameCategory('not-a-uuid', none, data({name: 'Hair'}))).resolves.toEqual({ok: false, message: 'Invalid request.'});
    await expect(setCategoryActive('../x', false, none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it('refuses an empty name before the backend', async () => {
    const fetchMock = backendWith();
    await expect(createCategory(none, data({name: ' '}))).resolves.toEqual({ok: false, message: 'Check all fields.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it('maps 409 to the name-taken message', async () => {
    backendWith(409);
    await expect(every.create()).resolves.toEqual({ok: false, message: 'A category of that name already exists.'});
  });
});
