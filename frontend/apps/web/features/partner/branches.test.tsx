import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), unstable_rethrow: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
const actions = vi.hoisted(() => ({save: vi.fn(), remove: vi.fn(), stylists: vi.fn()}));
vi.mock('./branches/actions', () => ({saveBranch: actions.save, deleteBranch: actions.remove, branchStylists: actions.stylists}));

beforeAll(() => {
  const d = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', '');};
  d.close = function (this: HTMLDialogElement) {if (!this.hasAttribute('open')) return; this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const branch = (id: string, name: string, extra: object = {}) => ({
  id,
  values: {name, address: '1 Main Road', city: 'Chennai', state: 'Tamil Nadu', postal_code: '600020', phone: '9000000000', status: 'active', login_id: 'adyar.desk', logo_upload_id: '', stylists: 2, created_at: '2026-12-01T10:00:00Z', is_main: false, ...extra},
});
const main = branch('b0', 'T Nagar Main', {is_main: true});
const adyar = branch('b1', 'Adyar Salon');

async function open(rows: object[], {write = true, role = 'TENANT_ADMIN', query = {}, total = -1, all = -1} = {}) {
  const shown = total < 0 ? rows.length : total;
  const permissions = ['tenant_admin.branches.read', ...(write ? ['tenant_admin.branches.write'] : [])];
  const fetchMock = stubBackend({
    SESSION_ENDPOINT: {body: {role, permissions, display_name: 'Asha'}},
    TENANT_ADMIN_BRANCHES_PATH: {body: {rows, total: shown, all_total: all < 0 ? shown : all, options: {city: [{value: 'Chennai', count: 1}]}}},
  });
  render(await PartnerPage({slug: 'branches', query}));
  return fetchMock;
}

describe('owner branches view', () => {
  it('lists each branch with initials, location, User ID, stylists, status and date', async () => {
    await open([adyar]);
    const table = within(screen.getByRole('table'));
    expect(table.getByText('AS')).toBeInTheDocument();
    for (const cell of ['Chennai, Tamil Nadu', 'adyar.desk', '2', 'Active']) expect(table.getByRole('cell', {name: cell})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: /Dec 2026/})).toBeInTheDocument();
  });

  it('sends the filters and the page to the backend', async () => {
    const fetchMock = await open([adyar], {query: {search: 'ady', city: 'Chennai', status: 'active', page: '2'}, total: 11});
    const asked = new URL(String(fetchMock.mock.calls.map(([url]) => String(url)).find((url) => url.includes('BRANCHES'))));
    expect(Object.fromEntries(asked.searchParams)).toEqual({search: 'ady', city: 'Chennai', status: 'active', limit: '10', cursor: Buffer.from('10').toString('base64url')});
    expect(screen.getByText('Page 2 of 2, 11 branches')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Previous'})).toHaveAttribute('href', '/partner/branches?search=ady&city=Chennai&status=active');
    expect(screen.getByRole('link', {name: 'Reset'})).toHaveAttribute('href', '/partner/branches');
    expect(screen.getByRole('searchbox', {name: 'Search'})).toHaveValue('ady');
  });

  it('says so when nothing matches', async () => {
    await open([], {query: {search: 'zzz'}, total: 0, all: 3});
    expect(screen.getByText('No branches match')).toBeInTheDocument();
  });

  it('checks the new-branch form before sending it', async () => {
    await open([]);
    await userEvent.click(screen.getByRole('button', {name: 'Add branch'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add branch'}));
    await userEvent.type(panel.getByLabelText(/^Password/), 'longenough');
    await userEvent.type(panel.getByLabelText(/^Confirm password/), 'different1');
    await userEvent.click(panel.getByRole('button', {name: 'Save branch'}));
    for (const message of ['Enter the branch name.', 'Enter a User ID.', 'Enter a 6-digit PIN code.', 'The passwords do not match.']) expect(panel.getByText(message)).toBeInTheDocument();
    expect(actions.save).not.toHaveBeenCalled();
  });

  it('shows and hides the password', async () => {
    await open([]);
    await userEvent.click(screen.getByRole('button', {name: 'Add branch'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add branch'}));
    const box = panel.getByLabelText(/^Password/);
    expect(box).toHaveAttribute('type', 'password');
    await userEvent.click(panel.getByRole('button', {name: 'Show password'}));
    expect(box).toHaveAttribute('type', 'text');
  });

  it('edits with the fields filled in and the password empty, and keeps them when the save fails', async () => {
    actions.save.mockResolvedValue({ok: false, message: 'Check the marked fields.', errors: {login_id: 'This User ID is already taken.'}});
    await open([adyar]);
    await userEvent.click(screen.getByRole('button', {name: 'Edit Adyar Salon'}));
    const panel = within(screen.getByRole('dialog', {name: 'Edit branch'}));
    expect(panel.getByLabelText(/^Branch name/)).toHaveValue('Adyar Salon');
    expect(panel.getByLabelText(/^New password/)).toHaveValue('');
    await userEvent.click(panel.getByRole('button', {name: 'Save branch'}));
    expect(await panel.findByText('This User ID is already taken.')).toBeInTheDocument();
    expect(panel.getByLabelText(/^Branch name/)).toHaveValue('Adyar Salon');
    expect(actions.save).toHaveBeenCalledWith('b1', expect.objectContaining({name: 'Adyar Salon', password: '', saved_login_id: 'adyar.desk'}));
  });

  it('shows the branch and its stylists', async () => {
    actions.stylists.mockResolvedValue([{id: 's1', name: 'Bala', email: 'bala@example.com', status: 'active'}]);
    await open([adyar]);
    await userEvent.click(screen.getByRole('button', {name: 'View Adyar Salon'}));
    const panel = within(screen.getByRole('dialog', {name: 'Adyar Salon'}));
    expect(await panel.findByText('Bala')).toBeInTheDocument();
    expect(panel.getByText('1 Main Road, Chennai, Tamil Nadu, 600020')).toBeInTheDocument();
  });

  it('asks before deleting, shows why it was refused, and offers no Delete for the main branch', async () => {
    actions.remove.mockResolvedValue({ok: false, message: 'This branch still has stylists. Move them to another branch first.'});
    await open([main, adyar]);
    expect(screen.getAllByRole('button', {name: 'Delete'})).toHaveLength(1);
    await userEvent.click(screen.getByRole('button', {name: 'Delete'}));
    expect(actions.remove).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', {name: 'Delete branch'}));
    expect(await screen.findByText(/Move them to another branch first/)).toBeInTheDocument();
  });

  it('gives a branch login its own branch to view, with no filters, Add, Edit or Delete', async () => {
    await open([adyar], {role: 'BRANCH', write: false});
    expect(screen.getByRole('heading', {name: 'My branch'})).toBeInTheDocument();
    expect(screen.queryByRole('search')).not.toBeInTheDocument();
    for (const name of ['Add branch', 'Edit Adyar Salon', 'Delete']) expect(screen.queryByRole('button', {name})).not.toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'View Adyar Salon'})).toBeInTheDocument();
  });
});
