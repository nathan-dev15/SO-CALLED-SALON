import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor} from '../management/config';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
vi.mock('../management/actions', () => ({mutate: (..._a: unknown[]) => Promise.resolve('Saved.'), deactivateStylist: vi.fn(), resendStylistInvitation: vi.fn()}));

beforeAll(() => {
  const d = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', '');};
  d.close = function (this: HTMLDialogElement) {this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const rows = [
  {id: '19cbbb32-8f1a-4c9c-83fe-ded1c88f0011', values: {name: 'Asha', email: 'asha@example.com', status: 'invited'}},
  {id: '19cbbb32-8f1a-4c9c-83fe-ded1c88f0012', values: {name: 'Bala', email: 'bala@example.com', status: 'active'}},
  {id: '19cbbb32-8f1a-4c9c-83fe-ded1c88f0013', values: {name: 'Chitra', email: 'chitra@example.com', status: 'disabled'}},
];

async function open(write = true, query: Record<string, string> = {}, customRows = rows) {
  const mod = moduleFor('TENANT_ADMIN', 'stylists')!;
  stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission, ...(write ? [mod.writePermission] : [])], display_name: 'Asha'}}, [mod.endpoint]: {body: {rows: customRows}}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug: 'stylists', query}));
}

describe('owner stylists view', () => {
  it('shows a status badge for each stylist', async () => {
    await open();
    const table = within(screen.getByRole('table'));
    expect(table.getByText('Invited')).toBeInTheDocument();
    expect(table.getByText('Active')).toBeInTheDocument();
    expect(table.getByText('Deactivated')).toBeInTheDocument();
  });

  it('adds a stylist in a panel with name and email', async () => {
    await open();
    await userEvent.click(screen.getByRole('button', {name: 'Add stylist'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add stylist'}));
    expect(panel.getByLabelText('name')).toBeInTheDocument();
    expect(panel.getByLabelText('email')).toBeInTheDocument();
  });

  it('shows only the table without write permission', async () => {
    await open(false);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Add stylist'})).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Edit'})).not.toBeInTheDocument();
    expect(screen.queryByRole('group', {name: /Actions for/})).not.toBeInTheDocument();
  });
});

describe('stylists status filter', () => {
  it('shows filter chips with counts', async () => {
    await open();
    expect(screen.getByRole('link', {name: 'All (3)'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Active (1)'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Invited (1)'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Deactivated (1)'})).toBeInTheDocument();
  });

  it('filters by active status', async () => {
    await open(true, {status: 'active'});
    const table = within(screen.getByRole('table'));
    expect(table.getByText('Bala')).toBeInTheDocument();
    expect(table.queryByText('Asha')).not.toBeInTheDocument();
    expect(table.queryByText('Chitra')).not.toBeInTheDocument();
    const chip = screen.getByRole('link', {name: 'Active (1)'});
    expect(chip).toHaveClass('ui-chip-active');
  });

  it('shows filtered empty state', async () => {
    const activeOnly = [{id: '1', values: {name: 'Bala', email: 'bala@example.com', status: 'active'}}];
    await open(true, {status: 'invited'}, activeOnly);
    expect(screen.getByText('No invited stylists')).toBeInTheDocument();
  });

  it('falls back to All for unknown status', async () => {
    await open(true, {status: 'bogus'});
    const table = within(screen.getByRole('table'));
    expect(table.getByText('Asha')).toBeInTheDocument();
    expect(table.getByText('Bala')).toBeInTheDocument();
    expect(table.getByText('Chitra')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'All (3)'})).toHaveClass('ui-chip-active');
  });

  it('renders zero-count chips', async () => {
    const noDisabled = [
      {id: '1', values: {name: 'Asha', email: 'asha@example.com', status: 'invited'}},
      {id: '2', values: {name: 'Bala', email: 'bala@example.com', status: 'active'}},
    ];
    await open(true, {}, noDisabled);
    expect(screen.getByRole('link', {name: 'Deactivated (0)'})).toBeInTheDocument();
  });
});
