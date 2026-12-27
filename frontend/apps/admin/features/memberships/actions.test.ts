import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {activatePlan, deletePlan, savePlan} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => { throw new Error('NOT_FOUND'); }}));

const ID = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
const PATH = 'SUPER_ADMIN_MEMBERSHIPS_PATH';
const initial = {ok: false, message: ''};
const GOOD: Record<string, string> = {price: '399', credit_value: '500', duration_months: '12'};
const form = (values: Record<string, string> = {}) => {
  const data = new FormData();
  for (const [key, value] of Object.entries({...GOOD, ...values})) data.set(key, value);
  return data;
};
const backendWith = (status = 200, permissions = ['super_admin.memberships.read', 'super_admin.memberships.write']) =>
  stubBackend({
    SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}},
    [PATH]: {body: {rows: []}, status},
    [`${PATH}/${ID}`]: {body: {rows: []}, status},
    [`${PATH}/${ID}/activate`]: {body: {rows: []}, status},
  });
const sent = (fetchMock: ReturnType<typeof backendWith>) => fetchMock.mock.calls[1] as unknown as [URL, RequestInit];

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('memberships actions', () => {
  it('saves a new draft', async () => {
    const fetchMock = backendWith(201);
    await expect(savePlan(undefined, initial, form())).resolves.toEqual({ok: true, message: 'Draft saved.'});
    const [url, init] = sent(fetchMock);
    expect(url.pathname).toBe(`/${PATH}`);
    expect(init.method).toBe('POST');
    expect(JSON.parse(String(init.body))).toEqual({values: {price: '399', credit_value: '500', duration_months: 12}});
  });

  it('changes a draft', async () => {
    const fetchMock = backendWith();
    await expect(savePlan(ID, initial, form())).resolves.toEqual({ok: true, message: 'Draft saved.'});
    const init = sent(fetchMock)[1];
    expect(init.method).toBe('PATCH');
    expect(JSON.parse(String(init.body))).toEqual({id: ID, values: {price: '399', credit_value: '500', duration_months: 12}});
  });

  it('activates a draft', async () => {
    const fetchMock = backendWith();
    await expect(activatePlan(ID, initial)).resolves.toEqual({ok: true, message: 'Plan activated.'});
    const [url, init] = sent(fetchMock);
    expect(url.pathname).toBe(`/${PATH}/${ID}/activate`);
    expect(init.method).toBe('POST');
  });

  it('deletes a draft', async () => {
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.memberships.read', 'super_admin.memberships.write']}},
      [PATH]: {body: {}},
      [`${PATH}/${ID}`]: {body: {}},
    });
    await expect(deletePlan(ID, initial)).resolves.toEqual({ok: true, message: 'Draft deleted.'});
    expect(sent(fetchMock as ReturnType<typeof backendWith>)[1].method).toBe('DELETE');
  });

  it.each<Record<string, string>>([{price: '-1'}, {credit_value: 'abc'}, {price: '1.005'}, {duration_months: '0'}, {duration_months: '121'}])('refuses %j before the backend', async (values) => {
    const fetchMock = backendWith();
    expect((await savePlan(undefined, initial, form(values))).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('refuses an id that is not one before the backend', async () => {
    const fetchMock = backendWith();
    expect((await activatePlan('../1', initial)).ok).toBe(false);
    expect((await deletePlan('../1', initial)).ok).toBe(false);
    expect((await savePlan('../1', initial, form())).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it.each([[404, 'not found'], [409, 'no longer a draft'], [503, 'unavailable']])('explains a %i', async (status, words) => {
    backendWith(status);
    const result = await activatePlan(ID, initial);
    expect(result.ok).toBe(false);
    expect(result.message).toContain(words);
  });

  it('refuses an admin who may only read', async () => {
    backendWith(200, ['super_admin.memberships.read']);
    await expect(savePlan(undefined, initial, form())).rejects.toThrow('NOT_FOUND');
    await expect(activatePlan(ID, initial)).rejects.toThrow('NOT_FOUND');
    await expect(deletePlan(ID, initial)).rejects.toThrow('NOT_FOUND');
  });
});
