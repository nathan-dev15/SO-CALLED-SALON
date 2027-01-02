import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../../test/stub-backend';
import {deleteBranch, saveBranch} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const id = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0011';
const entry = {name: ' Adyar ', login_id: 'Adyar.Desk', password: ' secret pass ', confirm: ' secret pass ', address: '1 Main Road', city: 'Chennai', state: 'Tamil Nadu', postal_code: '600020', phone: '9000000000', status: 'active'};

const backendWith = (status: number, body: unknown = {}, permissions = ['tenant_admin.branches.read', 'tenant_admin.branches.write'], role = 'TENANT_ADMIN') =>
  stubBackend({SESSION_ENDPOINT: {body: {role, permissions}}, TENANT_ADMIN_BRANCHES_PATH: {status, body}, [`TENANT_ADMIN_BRANCHES_PATH/${id}`]: {status, body}});
const sent = (fetchMock: ReturnType<typeof stubBackend>) => fetchMock.mock.calls.filter(([url]) => String(url).includes('BRANCHES')) as unknown as [URL, RequestInit][];

describe('saving a branch', () => {
  it('trims the fields, lowercases the User ID and sends the password as typed', async () => {
    const fetchMock = backendWith(201);
    await expect(saveBranch(undefined, entry)).resolves.toEqual({ok: true, message: 'Branch added.'});
    const [, init] = sent(fetchMock)[0]!;
    expect(init.method).toBe('POST');
    expect(JSON.parse(String(init.body)).values).toMatchObject({name: 'Adyar', login_id: 'adyar.desk', password: ' secret pass '});
  });

  it('keeps the old password when none is typed, and can remove the logo', async () => {
    const fetchMock = backendWith(200);
    await saveBranch(id, {...entry, password: '', confirm: '', saved_login_id: 'adyar.desk', logo_upload_id: ''});
    const {values} = JSON.parse(String(sent(fetchMock)[0]![1].body));
    expect(values).not.toHaveProperty('password');
    expect(values.logo_upload_id).toBe('');
  });

  it('puts a taken User ID beside its field', async () => {
    backendWith(409, {error: {code: 'login_id_taken'}});
    await expect(saveBranch(undefined, entry)).resolves.toMatchObject({ok: false, errors: {login_id: 'This User ID is already taken.'}});
  });

  it('refuses a session without write permission, such as a branch login', async () => {
    const fetchMock = backendWith(201, {}, ['tenant_admin.branches.read'], 'BRANCH');
    await expect(saveBranch(undefined, entry)).rejects.toThrow('NOT_FOUND');
    expect(sent(fetchMock)).toHaveLength(0);
  });

  it('says why a delete was refused', async () => {
    backendWith(409, {error: {code: 'branch_has_stylists'}});
    await expect(deleteBranch(id)).resolves.toEqual({ok: false, message: 'This branch still has stylists. Move them to another branch first.'});
  });
});
