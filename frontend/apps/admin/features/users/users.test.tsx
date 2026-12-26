import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {useState, type ReactNode} from 'react';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {parseList} from '../list/query';
import {USERS} from './query';
import {UsersView} from './users';
import {userFiles, userSessions} from './actions';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/users', useRouter: () => router}));
vi.mock('./actions', () => ({userSessions: vi.fn(), userFiles: vi.fn()}));

// jsdom has no native popover: a plain toggle stands in for it.
vi.mock('../../components/popover', () => ({
  Popover: ({label, trigger, children}: {label: string; trigger: ReactNode; children: (close: () => void) => ReactNode}) => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" aria-label={label} onClick={() => setOpen(!open)}>{trigger}</button>
        {open && <div role="group" aria-label={label}>{children(() => setOpen(false))}</div>}
      </>
    );
  },
}));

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
const rows = [user(ADA, 'Ada Owner', 'ada@x.test', 'TENANT_ADMIN'), user(ROB, 'Rob Customer', 'rob@x.test', 'CUSTOMER')];

const adaSession = {id: 's1', values: {account_name: 'Ada', account_email: 'ada@x.test', role: 'TENANT_ADMIN', audience: 'web', started_at: '2026-12-10T00:00:00Z', expires_at: '2026-12-11T00:00:00Z', revoked: false}};
const adaFile = {id: 'f1', values: {owner_name: 'Ada', owner_email: 'ada@x.test', original_name: 'logo.png', size: 2048, status: 'ready', created_at: '2026-12-09T00:00:00Z', key: 'k1'}};

const renderUsers = (query: Record<string, string> = {}) =>
  render(<UsersView query={parseList(USERS, query)} result={{rows, total: rows.length, all: rows.length, page: 1, options: {role: [{value: 'CUSTOMER', count: 1}, {value: 'TENANT_ADMIN', count: 1}]}}} />);

beforeEach(() => {
  vi.mocked(userSessions).mockImplementation(async (id) => (id === ADA ? {ok: true, rows: [adaSession]} : {ok: true, rows: []}));
  vi.mocked(userFiles).mockImplementation(async (id) => (id === ADA ? {ok: true, rows: [adaFile]} : {ok: true, rows: []}));
});

describe('users screen', () => {
  it('lists each account with its role and status', () => {
    renderUsers();
    const ada = within(screen.getByRole('row', {name: /Ada Owner/}));
    for (const text of ['ada@x.test', 'Salon owner', 'Active']) expect(ada.getByText(text)).toBeInTheDocument();
    expect(screen.getByText('2 accounts')).toBeInTheDocument();
    // Newest first is the default.
    expect(screen.getByRole('columnheader', {name: /Joined/})).toHaveAttribute('aria-sort', 'descending');
  });

  it('asks the server for one role, in the words the API knows', async () => {
    renderUsers();
    await userEvent.click(screen.getByRole('button', {name: /Filters/}));
    await userEvent.click(screen.getByRole('button', {name: 'Role: All roles'}));
    await userEvent.click(screen.getByRole('button', {name: /^Customer/}));
    expect(router.replace.mock.lastCall![0]).toBe('/dashboard/users?role=CUSTOMER');
  });

  it('reads one account\'s sessions and files per account id when the drawer opens', async () => {
    const {container} = renderUsers();
    await userEvent.click(within(screen.getByRole('row', {name: /Ada Owner/})).getByRole('button', {name: /^View/}));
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
    await userEvent.click(within(screen.getByRole('row', {name: /Rob Customer/})).getByRole('button', {name: /^View/}));
    const sheet = within(screen.getByRole('dialog', {name: 'Rob Customer'}));
    await userEvent.click(sheet.getByRole('tab', {name: 'Sessions'}));
    expect(await sheet.findByText('No sessions for this account.')).toBeInTheDocument();
  });

  it('surfaces a read failure rather than an empty list', async () => {
    vi.mocked(userSessions).mockResolvedValue({ok: false});
    renderUsers();
    await userEvent.click(within(screen.getByRole('row', {name: /Ada Owner/})).getByRole('button', {name: /^View/}));
    const sheet = within(screen.getByRole('dialog', {name: 'Ada Owner'}));
    await userEvent.click(sheet.getByRole('tab', {name: 'Sessions'}));
    expect(await sheet.findByRole('alert')).toHaveTextContent(/Could not load/);
  });

  it('says so when no account matches the search', () => {
    render(<UsersView query={parseList(USERS, {search: 'zzz'})} result={{rows: [], total: 0, all: 2, page: 1, options: {}}} />);
    expect(screen.getByRole('heading', {name: 'No accounts found for “zzz”'})).toBeInTheDocument();
  });
});
