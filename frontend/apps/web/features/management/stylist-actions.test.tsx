import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {deactivateStylist, resendStylistInvitation} from './actions';
import {ManagementPage} from './page';
import {readModule} from './repository';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const PATH = 'TENANT_ADMIN_STYLISTS_PATH';
const invitedId = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0011';
const activeId = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0012';
const disabledId = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0013';
const owner = {role: 'TENANT_ADMIN', permissions: ['tenant_admin.stylists.read', 'tenant_admin.stylists.write']};
const stylist = (id: string, name: string, status: unknown) => ({id, values: {name, email: `${id}@example.com`, status}});
const rows = [stylist(invitedId, 'Asha', 'invited'), stylist(activeId, 'Bala', 'active'), stylist(disabledId, 'Chitra', 'disabled')];

/** Serves the list, then answers every write with `status`. Returns the writes made. */
function backend(status = 200, session: object = owner) {
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}, [PATH]: {body: {rows}}});
  const writes: {path: string; method?: string; body?: unknown}[] = [];
  fetchMock.mockImplementation(async (input, ...rest: unknown[]) => {
    const init = rest[0] as RequestInit;
    const path = new URL(String(input)).pathname.slice(1);
    if (path === 'SESSION_ENDPOINT') return Response.json(session);
    if (init.method === 'GET') return Response.json({rows});
    writes.push({path, method: init.method, body: init.body ? JSON.parse(String(init.body)) : undefined});
    return Response.json(status === 202 ? {accepted: true} : {}, {status});
  });
  return writes;
}

const open = async () => render(await ManagementPage({role: 'TENANT_ADMIN', slug: 'stylists', query: {}}));
const actionsFor = (name: string) => within(screen.getByRole('group', {name: `Actions for ${name}`}));
const click = (name: string, button: string) => userEvent.click(actionsFor(name).getByRole('button', {name: button}));

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('stylist buttons', () => {
  it('offers resend only to invited stylists, and nothing to deactivated ones', async () => {
    backend();
    await open();
    const buttons = (name: string) => actionsFor(name).queryAllByRole('button').map(button => button.textContent);
    expect(buttons('Asha')).toEqual(['Resend invitation', 'Deactivate']);
    expect(buttons('Bala')).toEqual(['Deactivate']);
    expect(buttons('Chitra')).toEqual([]);
    expect(actionsFor('Chitra').getByText(/add them with the same email/)).toBeInTheDocument();
  });

  it('offers no button without the write permission', async () => {
    backend(200, {...owner, permissions: ['tenant_admin.stylists.read']});
    await open();
    expect(screen.queryByRole('button', {name: 'Deactivate'})).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Resend invitation'})).not.toBeInTheDocument();
  });
});

describe('deactivate', () => {
  it('asks first and sends nothing when the owner keeps the stylist', async () => {
    const writes = backend();
    await open();
    await click('Bala', 'Deactivate');
    expect(actionsFor('Bala').getByText(/Deactivate Bala\?/)).toBeInTheDocument();
    expect(writes).toEqual([]);
    await click('Bala', 'Keep stylist');
    expect(actionsFor('Bala').getByRole('button', {name: 'Deactivate'})).toBeInTheDocument();
    expect(writes).toEqual([]);
  });

  it('sends the status after the confirmation and refreshes the screen', async () => {
    const writes = backend();
    await open();
    await click('Bala', 'Deactivate');
    await click('Bala', 'Yes, deactivate');
    expect(await actionsFor('Bala').findByText('Stylist deactivated.')).toBeInTheDocument();
    expect(writes).toEqual([{path: PATH, method: 'PATCH', body: {id: activeId, values: {status: 'disabled'}}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/partner/stylists');
  });

  it.each([
    [404, 'This record no longer exists. Reload the page.'],
    [409, 'This stylist could not be deactivated. Reload the page.'],
    [422, 'The server did not accept these values. Check them and try again.'],
    [503, 'Service unavailable.'],
  ])('reports a %i and does not refresh', async (status, message) => {
    backend(status);
    await expect(deactivateStylist(activeId)).resolves.toBe(message);
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe('resend invitation', () => {
  it('posts to the invite route of that stylist', async () => {
    const writes = backend(202);
    await open();
    await click('Asha', 'Resend invitation');
    expect(await actionsFor('Asha').findByText('Invitation resend requested.')).toBeInTheDocument();
    expect(writes).toEqual([{path: `${PATH}/${invitedId}/invite`, method: 'POST', body: undefined}]);
  });

  it.each([
    [404, 'This record no longer exists. Reload the page.'],
    [409, 'This stylist has already accepted the invitation or is deactivated. Reload the page.'],
    [429, 'Too many requests. Wait a moment and try again.'],
    [503, 'Service unavailable.'],
  ])('shows the message for a %i', async (status, message) => {
    backend(status);
    await open();
    await click('Asha', 'Resend invitation');
    expect(await actionsFor('Asha').findByText(message)).toBeInTheDocument();
  });
});

describe.each([
  ['deactivate', deactivateStylist],
  ['resend', resendStylistInvitation],
])('%s: forged calls', (_label, action) => {
  it.each(['', 's1', '../s1', 's1/invite', 'a b', 'a'.repeat(65), undefined, {id: invitedId}])('refuses the id %j', async id => {
    const writes = backend();
    await expect(action(id as string)).resolves.toBe('Invalid request.');
    expect(writes).toEqual([]);
  });

  it.each([
    ['a stylist session', {role: 'STYLIST', permissions: owner.permissions}],
    ['an owner without the write permission', {...owner, permissions: ['tenant_admin.stylists.read']}],
  ])('refuses %s', async (_case, session) => {
    const writes = backend(200, session);
    await expect(action(invitedId)).rejects.toThrow('NOT_FOUND');
    expect(writes).toEqual([]);
  });
});

describe('stylist status from the backend', () => {
  it.each([undefined, null, 'unknown'])('treats the status %j as a failed load', async status => {
    stubBackend({SESSION_ENDPOINT: {body: owner}, [PATH]: {body: {rows: [stylist(invitedId, 'Asha', status)]}}});
    await expect(readModule('TENANT_ADMIN', 'stylists')).resolves.toBeNull();
  });
});
