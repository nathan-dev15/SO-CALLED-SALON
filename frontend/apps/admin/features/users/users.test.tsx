import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {Users} from './users';
import {userFiles, userSessions} from './actions';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/users'}));
vi.mock('./actions', () => ({userSessions: vi.fn(), userFiles: vi.fn()}));

beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
    this.querySelector<HTMLElement>('button, [href], input, select, textarea')?.focus();
  };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

const ADA = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
const ROB = '4a2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3b';
const user = (id: string, name: string, email: string, role: string) => ({id, values: {name, email, role, status: 'active', created_at: '2026-12-01T00:00:00Z'}});
const rows = [user(ADA, 'Ada Owner', 'ada@x.test', 'tenant_admin'), user(ROB, 'Rob Customer', 'rob@x.test', 'customer')];

const adaSession = {id: 's1', values: {account_name: 'Ada', account_email: 'ada@x.test', role: 'tenant_admin', audience: 'web', started_at: '2026-12-10T00:00:00Z', expires_at: '2026-12-11T00:00:00Z', revoked: false}};
const adaFile = {id: 'f1', values: {owner_name: 'Ada', owner_email: 'ada@x.test', original_name: 'logo.png', size: 2048, status: 'ready', created_at: '2026-12-09T00:00:00Z', key: 'k1'}};

const renderUsers = (role = '') => render(<Users rows={rows} search="" role={role} />);

beforeEach(() => {
  vi.mocked(userSessions).mockImplementation(async (id) => (id === ADA ? {ok: true, rows: [adaSession]} : {ok: true, rows: []}));
  vi.mocked(userFiles).mockImplementation(async (id) => (id === ADA ? {ok: true, rows: [adaFile]} : {ok: true, rows: []}));
});

describe('users screen', () => {
  it('offers a role filter chip row and lists each account with role and status badges', () => {
    renderUsers();
    for (const chip of ['All', 'Customer', 'Owner', 'Stylist', 'Admin']) expect(screen.getByRole('link', {name: chip})).toBeInTheDocument();
    expect(within(screen.getByRole('row', {name: /Ada Owner/})).getByText('Salon owner')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Owner'})).toHaveAttribute('href', '/dashboard/users?role=tenant_admin');
  });

  it('marks the active role chip', () => {
    renderUsers('customer');
    expect(screen.getByRole('link', {name: 'Customer'})).toHaveAttribute('aria-current', 'true');
    expect(screen.getByRole('link', {name: 'All'})).not.toHaveAttribute('aria-current');
  });

  it('reads one account\'s sessions and files per account id when the drawer opens', async () => {
    const {container} = renderUsers();
    await userEvent.click(within(screen.getByRole('row', {name: /Ada Owner/})).getByRole('button', {name: 'View'}));
    expect(userSessions).toHaveBeenCalledWith(ADA);
    expect(userFiles).toHaveBeenCalledWith(ADA);
    const sheet = within(screen.getByRole('dialog', {name: 'Ada Owner'}));
    await userEvent.click(sheet.getByRole('tab', {name: 'Sessions'}));
    expect(await sheet.findByRole('cell', {name: 'web'})).toBeInTheDocument();
    // Only the account's own session is shown — this account's list is what the server returned.
    expect(sheet.getAllByRole('row').filter((r) => r.querySelector('td')).length).toBe(1);
    await userEvent.click(sheet.getByRole('tab', {name: 'Files'}));
    expect(await sheet.findByText('logo.png')).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('shows a named empty state for an account with no sessions', async () => {
    renderUsers();
    await userEvent.click(within(screen.getByRole('row', {name: /Rob Customer/})).getByRole('button', {name: 'View'}));
    const sheet = within(screen.getByRole('dialog', {name: 'Rob Customer'}));
    await userEvent.click(sheet.getByRole('tab', {name: 'Sessions'}));
    expect(await sheet.findByText('No sessions for this account.')).toBeInTheDocument();
  });

  it('surfaces a read failure rather than an empty list', async () => {
    vi.mocked(userSessions).mockResolvedValue({ok: false});
    renderUsers();
    await userEvent.click(within(screen.getByRole('row', {name: /Ada Owner/})).getByRole('button', {name: 'View'}));
    const sheet = within(screen.getByRole('dialog', {name: 'Ada Owner'}));
    await userEvent.click(sheet.getByRole('tab', {name: 'Sessions'}));
    expect(await sheet.findByRole('alert')).toHaveTextContent(/Could not load/);
  });

  it('says so when no account matches the view', () => {
    render(<Users rows={[]} search="zzz" role="" />);
    expect(screen.getByText('No accounts match this view.')).toBeInTheDocument();
  });
});
