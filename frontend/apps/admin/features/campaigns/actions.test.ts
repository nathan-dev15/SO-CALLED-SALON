import {beforeEach, describe, expect, it, vi} from 'vitest';
import type {ActionResult} from '@salon/ui';
import {stubBackend} from '../../../../test/stub-backend';
import {deleteDraft, saveDraft} from './actions';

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
const referral = {referrer_points: '500', friend_points: '0', invite_limit: '50'};
const sponsored = {name: ' New year ', placement_note: 'Top of search', starts_on: '2027-01-01', ends_on: '2027-01-31'};
const pack = {name: 'Five', services: 'Haircut', visits: '5', price: '1999.50'};

const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.campaigns.read', 'super_admin.campaigns.write']};
const backendWith = (status = 200, session: object = admin) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_CAMPAIGNS_PATH', '/api/v1/admin/campaigns');
  const answerSession = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) => {
    if (new URL(String(input)).pathname === '/SESSION_ENDPOINT') return answerSession(input);
    return status === 204 ? new Response(null, {status}) : Response.json({rows: []}, {status});
  });
  return fetchMock;
};
const writes = (fetchMock: ReturnType<typeof backendWith>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][])
    .filter(([url]) => url.pathname !== '/SESSION_ENDPOINT')
    .map(([url, init]) => ({method: init.method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : undefined}));

const every = {
  create: () => saveDraft('package', undefined, none, data(pack)),
  update: () => saveDraft('package', ID, none, data(pack)),
  delete: () => deleteDraft(ID, none),
};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe.each(Object.entries(every))('%s draft: access', (_name, call) => {
  it.each([
    ['without the write permission', {...admin, permissions: ['super_admin.campaigns.read']}],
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

describe('campaign draft writes', () => {
  it.each([
    ['referral', referral, {kind: 'referral', config: {referrer_points: 500, friend_points: 0, invite_limit: 50}}],
    ['sponsored', sponsored, {kind: 'sponsored', name: 'New year', config: {placement_note: 'Top of search', starts_on: '2027-01-01', ends_on: '2027-01-31'}}],
    ['package', pack, {kind: 'package', name: 'Five', config: {services: 'Haircut', visits: 5, price: '1999.50'}}],
  ] as const)('creates a %s draft', async (kind, form, values) => {
    const fetchMock = backendWith(201);
    await expect(saveDraft(kind, undefined, none, data(form))).resolves.toEqual({ok: true, message: 'Draft saved.'});
    expect(writes(fetchMock)).toEqual([{method: 'POST', path: '/api/v1/admin/campaigns', body: {values}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('changes a draft with PATCH {id, values}', async () => {
    const fetchMock = backendWith();
    await every.update();
    expect(writes(fetchMock)[0]).toMatchObject({method: 'PATCH', body: {id: ID, values: {kind: 'package'}}});
  });

  it('deletes a draft by its id', async () => {
    const fetchMock = backendWith(204);
    await expect(every.delete()).resolves.toEqual({ok: true, message: 'Draft deleted.'});
    expect(writes(fetchMock)).toEqual([{method: 'DELETE', path: `/api/v1/admin/campaigns/${ID}`, body: undefined}]);
  });

  it.each([
    ['referral', {...referral, invite_limit: '0'}],
    ['referral', {...referral, friend_points: '1.5'}],
    ['sponsored', {...sponsored, ends_on: '2026-12-31'}],
    ['sponsored', {...sponsored, name: ' '}],
    ['package', {...pack, price: '0'}],
    ['package', {...pack, visits: '1'}],
    ['lottery', pack],
  ])('refuses a bad %s draft before the backend', async (kind, form) => {
    const fetchMock = backendWith();
    const result = await saveDraft(kind as 'package', undefined, none, data(form));
    expect(result.ok).toBe(false);
    expect(writes(fetchMock)).toEqual([]);
  });

  it('refuses a non-UUID id before the backend', async () => {
    const fetchMock = backendWith();
    await expect(deleteDraft('../x', none)).resolves.toEqual({ok: false, message: 'Invalid request.'});
    await expect(saveDraft('package', 'x', none, data(pack))).resolves.toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });
});
