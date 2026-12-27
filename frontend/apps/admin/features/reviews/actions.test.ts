import {beforeEach, describe, expect, it, vi} from 'vitest';
import type {ActionResult} from '@salon/ui';
import {stubBackend} from '../../../../test/stub-backend';
import {setReviewStatus} from './actions';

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
const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.reviews.read', 'super_admin.reviews.write']};
const backendWith = (status = 200, session: object = admin) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_REVIEWS_PATH', '/api/v1/admin/reviews');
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
});

describe('review moderation writes', () => {
  it.each([
    ['without the write permission', {...admin, permissions: ['super_admin.reviews.read']}],
    ['without MFA', {...admin, mfa_verified: false}],
    ['for another role', {...admin, role: 'TENANT_ADMIN'}],
  ])('is refused %s', async (_label, session) => {
    const fetchMock = backendWith(200, session);
    await expect(setReviewStatus(ID, 'hidden', none)).rejects.toThrow('NOT_FOUND');
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([404, 422, 429, 503])('reports status %i and does not reload the screen', async (status) => {
    backendWith(status);
    const result = await setReviewStatus(ID, 'hidden', none);
    expect(result.ok).toBe(false);
    expect(result.message).not.toBe('');
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it.each([
    ['hidden', 'Review hidden.'],
    ['visible', 'Review restored.'],
  ] as const)('sends PATCH with status %s', async (status, message) => {
    const fetchMock = backendWith();
    await expect(setReviewStatus(ID, status, none)).resolves.toEqual({ok: true, message});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/reviews', body: {id: ID, values: {status}}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('refuses a bad id or status before the backend', async () => {
    const fetchMock = backendWith();
    await expect(setReviewStatus('../x', 'hidden', none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    await expect(setReviewStatus(ID, 'deleted' as 'hidden', none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });
});
