import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, describe, expect, it, vi} from 'vitest';
import {Users} from './users';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/users'}));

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

const user = (id: string, name: string, email: string, role: string) => ({id, values: {name, email, role, status: 'active', created_at: '2026-12-01T00:00:00Z'}});
const rows = [user('u1', 'Ada Owner', 'ada@x.test', 'tenant_admin'), user('u2', 'Rob Customer', 'rob@x.test', 'customer')];
const sessions = [
  {id: 's1', values: {account_name: 'Ada', account_email: 'ada@x.test', role: 'tenant_admin', audience: 'web', started_at: '2026-12-10T00:00:00Z', expires_at: '2026-12-11T00:00:00Z', revoked: false}},
  {id: 's2', values: {account_name: 'Rob', account_email: 'rob@x.test', role: 'customer', audience: 'web', started_at: '2026-12-10T00:00:00Z', expires_at: '2026-12-11T00:00:00Z', revoked: false}},
];
const files = [{id: 'f1', values: {owner_name: 'Ada', owner_email: 'ada@x.test', original_name: 'logo.png', size: 2048, status: 'ready', created_at: '2026-12-09T00:00:00Z', key: 'k1'}}];

const renderUsers = (role = '') => render(<Users rows={rows} sessions={sessions} files={files} search="" role={role} />);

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

  it('opens a detail drawer with read-only Sessions and Files tabs, sliced to that account', async () => {
    const {container} = renderUsers();
    await userEvent.click(within(screen.getByRole('row', {name: /Ada Owner/})).getByRole('button', {name: 'View'}));
    const sheet = within(screen.getByRole('dialog', {name: 'Ada Owner'}));
    await userEvent.click(sheet.getByRole('tab', {name: 'Sessions'}));
    expect(sheet.getByRole('cell', {name: 'web'})).toBeInTheDocument();
    // Only Ada's one session is shown, not Rob's.
    expect(sheet.getAllByRole('row').filter((r) => r.querySelector('td')).length).toBe(1);
    await userEvent.click(sheet.getByRole('tab', {name: 'Files'}));
    expect(sheet.getByText('logo.png')).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('says so when no account matches the view', () => {
    render(<Users rows={[]} sessions={sessions} files={files} search="zzz" role="" />);
    expect(screen.getByText('No accounts match this view.')).toBeInTheDocument();
  });
});
