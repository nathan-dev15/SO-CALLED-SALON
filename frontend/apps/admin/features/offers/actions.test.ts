import {beforeEach, describe, expect, it, vi} from 'vitest';
import type {ActionResult} from '@salon/ui';
import {stubBackend} from '../../../../test/stub-backend';
import {deleteOffer, saveOffer} from './actions';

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
const VALUES = {name: ' Pongal ', eligibility: 'Chennai', discount_type: 'amount', value: '10', starts_on: '2026-12-26', ends_on: '2027-01-25', status: 'draft'};
const data = (values: Record<string, string>) => {
  const form = new FormData();
  for (const [name, value] of Object.entries(values)) form.set(name, value);
  return form;
};
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.offers.read', 'super_admin.offers.write']};
const backendWith = (status = 200, session: object = admin) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_OFFERS_PATH', '/api/v1/admin/offers');
  const answerSession = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) =>
    new URL(String(input)).pathname === '/SESSION_ENDPOINT' ? answerSession(input) : new Response(status === 204 ? null : '{}', {status}),
  );
  return fetchMock;
};
const writes = (fetchMock: ReturnType<typeof backendWith>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][])
    .filter(([url]) => url.pathname !== '/SESSION_ENDPOINT')
    .map(([url, init]) => ({method: init.method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : undefined}));

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
  revalidatePath.mockClear();
});

describe.each([
  ['save', () => saveOffer(undefined, none, data(VALUES))],
  ['delete', () => deleteOffer(ID, none)],
] as const)('%s offer: access', (_name, call) => {
  it('is refused without the write permission', async () => {
    const fetchMock = backendWith(200, {...admin, permissions: ['super_admin.offers.read']});
    await expect(call()).rejects.toThrow('NOT_FOUND');
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([404, 409, 422, 429, 503])('reports status %i', async (status) => {
    backendWith(status);
    const result = await call();
    expect(result.ok).toBe(false);
    expect(result.message).not.toBe('');
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe('offer writes', () => {
  it('creates with POST {values}', async () => {
    const fetchMock = backendWith(201);
    await expect(saveOffer(undefined, none, data(VALUES))).resolves.toEqual({ok: true, message: 'Offer created.'});
    expect(writes(fetchMock)).toEqual([{method: 'POST', path: '/api/v1/admin/offers', body: {values: {...VALUES, name: 'Pongal'}}}]);
  });

  it('edits with PATCH {id, values}', async () => {
    const fetchMock = backendWith();
    await expect(saveOffer(ID, none, data({...VALUES, status: 'paused'}))).resolves.toEqual({ok: true, message: 'Offer saved.'});
    expect(writes(fetchMock)[0]).toMatchObject({method: 'PATCH', body: {id: ID, values: {status: 'paused'}}});
  });

  it('deletes one record', async () => {
    const fetchMock = backendWith(204);
    await expect(deleteOffer(ID, none)).resolves.toEqual({ok: true, message: 'Offer deleted.'});
    expect(writes(fetchMock)).toEqual([{method: 'DELETE', path: `/api/v1/admin/offers/${ID}`, body: undefined}]);
  });

  it.each([
    [{discount_type: 'percent', value: '101'}, 'A percentage is at most 100.'],
    [{value: '0'}, 'The discount must be more than zero.'],
    [{ends_on: '2026-12-25'}, 'The end date must not be before the start date.'],
    [{name: ' '}, 'Check all fields.'],
    [{value: '1.005'}, 'Check all fields.'],
  ])('refuses %o before the backend', async (wrong, message) => {
    const fetchMock = backendWith(201);
    await expect(saveOffer(undefined, none, data({...VALUES, ...wrong}))).resolves.toEqual({ok: false, message});
    expect(writes(fetchMock)).toEqual([]);
  });

  it('refuses a non-UUID id', async () => {
    const fetchMock = backendWith();
    await expect(deleteOffer('../x', none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    await expect(saveOffer('nope', none, data(VALUES))).resolves.toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });
});
