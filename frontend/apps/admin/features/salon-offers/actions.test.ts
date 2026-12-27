import {beforeEach, describe, expect, it, vi} from 'vitest';
import type {ActionResult} from '@salon/ui';
import {stubBackend} from '../../../../test/stub-backend';
import {setModeration} from './actions';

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
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.salon_offers.read', 'super_admin.salon_offers.write']};
const backendWith = (status = 200, session: object = admin) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_SALON_OFFERS_PATH', '/api/v1/admin/salon-offers');
  const answerSession = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) =>
    new URL(String(input)).pathname === '/SESSION_ENDPOINT' ? answerSession(input) : Response.json({rows: []}, {status}),
  );
  return fetchMock;
};
const writes = (fetchMock: ReturnType<typeof backendWith>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][])
    .filter(([url]) => url.pathname !== '/SESSION_ENDPOINT')
    .map(([url, init]) => ({method: init.method, path: url.pathname, body: JSON.parse(String(init.body))}));

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
  revalidatePath.mockClear();
});

describe('salon offer moderation', () => {
  it.each([
    ['blocked', 'Offer blocked.'],
    ['approved', 'Offer unblocked.'],
  ] as const)('sends PATCH {moderation: %s}', async (moderation, message) => {
    const fetchMock = backendWith();
    await expect(setModeration(ID, moderation, none)).resolves.toEqual({ok: true, message});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/salon-offers', body: {id: ID, values: {moderation}}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('is refused without the write permission', async () => {
    const fetchMock = backendWith(200, {...admin, permissions: ['super_admin.salon_offers.read']});
    await expect(setModeration(ID, 'blocked', none)).rejects.toThrow('NOT_FOUND');
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([404, 422, 429, 503])('reports status %i', async (status) => {
    backendWith(status);
    const result = await setModeration(ID, 'blocked', none);
    expect(result.ok).toBe(false);
    expect(result.message).not.toBe('');
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('refuses a non-UUID id before the backend', async () => {
    const fetchMock = backendWith();
    await expect(setModeration('../x', 'blocked', none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });
});
