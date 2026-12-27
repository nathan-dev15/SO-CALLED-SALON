import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {changeOwnerEmail, changeStatus, createSalon, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const none: SalonResult = {ok: false, message: ''};
const details = {name: ' Lime Studio ', owner_name: 'Test Owner', owner_email: 'owner@example.test', city: 'Chennai', area: 'Adyar'};
const ids = {category_id: '11111111-1111-4111-8111-111111111111', email_code_id: '22222222-2222-4222-8222-222222222222'};
const data = (values: Record<string, string> = details) => {
  const form = new FormData();
  for (const [name, value] of Object.entries(values)) form.set(name, value);
  return form;
};

const admin = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.tenants.read', 'super_admin.tenants.write']};
const backendWith = (status = 200, session: object = admin) => {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv('SUPER_ADMIN_TENANTS_PATH', '/api/v1/admin/tenants');
  const answerSession = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (input) =>
    new URL(String(input)).pathname === '/SESSION_ENDPOINT' ? answerSession(input) : Response.json({}, {status}),
  );
  return fetchMock;
};
/** The requests made after the session check. */
const writes = (fetchMock: ReturnType<typeof backendWith>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][])
    .filter(([url]) => url.pathname !== '/SESSION_ENDPOINT')
    .map(([url, init]) => ({method: init.method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : undefined}));

const every = {
  create: () => createSalon(none, data({...details, ...ids})),
  update: () => updateSalon('tenant-1', none, data()),
  approve: () => setApproval('tenant-1', true, none),
  resend: () => resendInvitation('tenant-1', none),
  'change status': () => changeStatus('tenant-1', 'suspended', none),
  'change owner email': () => changeOwnerEmail('tenant-1', none, data({owner_email: 'new@example.test'})),
};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe.each(Object.entries(every))('%s salon: access', (_name, call) => {
  it.each([
    ['without the write permission', {...admin, permissions: ['super_admin.tenants.read']}],
    ['without MFA', {...admin, mfa_verified: false}],
    ['for another role', {...admin, role: 'TENANT_ADMIN'}],
  ])('is refused %s', async (_label, session) => {
    const fetchMock = backendWith(200, session);
    await expect(call()).rejects.toThrow('NOT_FOUND');
    expect(writes(fetchMock)).toEqual([]);
  });

  it('is refused without a session cookie', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = backendWith();
    await expect(call()).rejects.toThrow('NOT_FOUND');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([404, 409, 422, 429, 503])('reports status %i and does not reload the screen', async (status) => {
    backendWith(status);
    const result = await call();
    expect(result.ok).toBe(false);
    expect(result.message).not.toBe('');
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('reports a backend that cannot be reached', async () => {
    const fetchMock = backendWith();
    const answer = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input) => {
      if (new URL(String(input)).pathname === '/SESSION_ENDPOINT') return answer(input);
      throw new Error('offline');
    });
    await expect(call()).resolves.toEqual({ok: false, message: 'Service unavailable. Try again.'});
  });
});

describe('salon writes', () => {
  it('create sends the trimmed values', async () => {
    const fetchMock = backendWith(201);
    await expect(every.create()).resolves.toMatchObject({ok: true});
    expect(writes(fetchMock)).toEqual([{method: 'POST', path: '/api/v1/admin/tenants', body: {values: {...details, ...ids, name: 'Lime Studio'}}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('treats a phone left as only the country code as blank, and keeps a number typed after it', async () => {
    const fetchMock = backendWith(201);
    await createSalon(none, data({...details, ...ids, phone: '+91 '}));
    await createSalon(none, data({...details, ...ids, phone: '+91 98765 43210'}));
    const phones = writes(fetchMock).map(({body}) => body.values.phone);
    expect(phones).toEqual(['', '+91 98765 43210']);
  });

  it('edit sends only name, city and area', async () => {
    const fetchMock = backendWith();
    await expect(updateSalon('tenant-1', none, data({...details, status: 'approved'}))).resolves.toEqual({ok: true, message: 'Saved.'});
    expect(writes(fetchMock)).toEqual([
      {method: 'PATCH', path: '/api/v1/admin/tenants', body: {id: 'tenant-1', values: {name: 'Lime Studio', city: 'Chennai', area: 'Adyar'}}},
    ]);
  });

  it.each([
    [true, 'approved', 'Salon approved.'],
    [false, 'pending', 'Approval withdrawn.'],
  ])('approve=%s sends status %s', async (approve, status, message) => {
    const fetchMock = backendWith();
    await expect(setApproval('tenant-1', approve, none)).resolves.toEqual({ok: true, message});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/tenants', body: {id: 'tenant-1', values: {status}}}]);
  });

  it('changing the owner email sends only the normalized email', async () => {
    const fetchMock = backendWith();
    await expect(changeOwnerEmail('tenant-1', none, data({...details, owner_email: ' New@Example.TEST '}))).resolves.toEqual({ok: true, message: 'Owner email saved.'});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/tenants', body: {id: 'tenant-1', values: {owner_email: 'new@example.test'}}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it.each([
    [409, 'The owner has already accepted, or this email address already owns or works at a business.'],
    [422, 'This email address cannot be used for a salon owner.'],
  ])('explains status %i for an owner email', async (status, message) => {
    backendWith(status);
    await expect(every['change owner email']()).resolves.toEqual({ok: false, message});
  });

  it.each(['', 'nope', `${'a'.repeat(250)}@example.test`])('refuses the owner email "%s" before the backend', async (owner_email) => {
    const fetchMock = backendWith();
    await expect(changeOwnerEmail('tenant-1', none, data({owner_email}))).resolves.toEqual({ok: false, message: 'Enter a valid owner email.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it('refuses a bad id for an owner email change', async () => {
    const fetchMock = backendWith();
    await expect(changeOwnerEmail('a/b', none, data({owner_email: 'new@example.test'}))).resolves.toMatchObject({message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it('resend posts to the salon with no body', async () => {
    const fetchMock = backendWith(202);
    await expect(every.resend()).resolves.toMatchObject({ok: true});
    expect(writes(fetchMock)).toEqual([{method: 'POST', path: '/api/v1/admin/tenants/tenant-1/invite', body: undefined}]);
  });

  it.each([
    [every.create, 'This owner email is already registered.'],
    [every.resend, 'The owner has already accepted the invitation.'],
  ])('gives 409 its own message', async (call, message) => {
    backendWith(409);
    await expect(call()).resolves.toEqual({ok: false, message});
  });

  it.each([
    ['a missing field', {...details, city: ' '}, 'Check all fields.'],
    ['a bad owner email', {...details, owner_email: 'nope'}, 'Enter a valid owner email.'],
    ['a salon name over 120 characters', {...details, name: 'n'.repeat(121)}, 'Check all fields.'],
    ['an owner name over 120 characters', {...details, owner_name: 'n'.repeat(121)}, 'Check all fields.'],
  ])('refuses %s before the backend', async (_label, values, message) => {
    const fetchMock = backendWith();
    await expect(createSalon(none, data({...ids, ...values}))).resolves.toEqual({ok: false, message});
    expect(writes(fetchMock)).toEqual([]);
  });

  it('accepts salon and owner names of 120 characters', async () => {
    backendWith(201);
    await expect(createSalon(none, data({...details, ...ids, name: 'n'.repeat(120), owner_name: 'o'.repeat(120)}))).resolves.toMatchObject({ok: true});
  });

  it('refuses an edited name over 120 characters before the backend', async () => {
    const fetchMock = backendWith();
    await expect(updateSalon('tenant-1', none, data({...details, name: 'n'.repeat(121)}))).resolves.toEqual({ok: false, message: 'Check all fields.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each(['', '../users', 'a/b', 'a'.repeat(65)])('refuses the id "%s"', async (id) => {
    const fetchMock = backendWith();
    for (const call of [() => updateSalon(id, none, data()), () => setApproval(id, true, none), () => resendInvitation(id, none)]) {
      await expect(call()).resolves.toEqual({ok: false, message: 'Invalid request.'});
    }
    expect(writes(fetchMock)).toEqual([]);
  });

  it('refuses an approval flag that is not a boolean', async () => {
    const fetchMock = backendWith();
    await expect(setApproval('tenant-1', 'yes' as unknown as boolean, none)).resolves.toMatchObject({message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });
});

describe('changeStatus', () => {
  it.each([
    ['active', 'Salon is active.'],
    ['rejected', 'Salon rejected.'],
    ['suspended', 'Salon suspended.'],
  ] as const)('sends PATCH {status: %s} to the status path', async (status, message) => {
    const fetchMock = backendWith();
    expect(await changeStatus('tenant-1', status, none)).toEqual({ok: true, message});
    expect(writes(fetchMock)).toEqual([{method: 'PATCH', path: '/api/v1/admin/tenants/tenant-1/status', body: {status}}]);
    expect(revalidatePath).toHaveBeenCalled();
  });

  it('refuses an unknown status and a bad id before the backend', async () => {
    const fetchMock = backendWith();
    expect(await changeStatus('tenant-1', 'deleted' as never, none)).toEqual({ok: false, message: 'Invalid request.'});
    expect(await changeStatus('../x', 'active', none)).toEqual({ok: false, message: 'Invalid request.'});
    expect(writes(fetchMock)).toEqual([]);
  });

  it.each([
    [404, 'This salon was not found. Reload the page.'],
    [422, 'This salon cannot move to that status from its current one. Reload the page.'],
    [429, 'Too many requests. Wait a few minutes and try again.'],
    [500, 'Service unavailable. Try again.'],
  ])('maps a %s answer to a message', async (status, message) => {
    backendWith(status);
    expect(await changeStatus('tenant-1', 'active', none)).toEqual({ok: false, message});
  });
});
