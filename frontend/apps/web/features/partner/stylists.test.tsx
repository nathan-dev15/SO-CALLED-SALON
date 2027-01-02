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

const branchRow = (id: string, name: string) => ({id, values: {name, status: 'active'}});

async function open(write = true, role = 'TENANT_ADMIN') {
  const own = [branchRow('b1', 'Adyar'), ...(role === 'BRANCH' ? [] : [branchRow('b2', 'Velachery')])];
  const mod = moduleFor('TENANT_ADMIN', 'stylists')!;
  stubBackend({SESSION_ENDPOINT: {body: {role, permissions: [mod.permission, 'tenant_admin.branches.read', ...(write ? [mod.writePermission] : [])], display_name: 'Asha'}}, [mod.endpoint]: {body: {rows}}, TENANT_ADMIN_BRANCHES_PATH: {body: {rows: own}}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug: 'stylists', query: {}}));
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
    expect(panel.getByRole('textbox', {name: 'Name'})).toBeInTheDocument();
    expect(panel.getByRole('textbox', {name: 'Email'})).toBeInTheDocument();
    expect(panel.getByRole('combobox', {name: 'Branch'})).toBeInTheDocument();
  });

  it('searches the active branches and picks one', async () => {
    await open();
    await userEvent.click(screen.getByRole('button', {name: 'Add stylist'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add stylist'}));
    const box = panel.getByRole('combobox', {name: 'Branch'});
    await userEvent.type(box, 'vel');
    expect(panel.queryByRole('option', {name: 'Adyar'})).not.toBeInTheDocument();
    await userEvent.keyboard('{Enter}');
    expect(box).toHaveValue('Velachery');
  });

  it('asks for a branch before saving', async () => {
    await open();
    await userEvent.click(screen.getByRole('button', {name: 'Add stylist'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add stylist'}));
    await userEvent.type(panel.getByRole('textbox', {name: 'Name'}), 'Deepa');
    await userEvent.type(panel.getByRole('textbox', {name: 'Email'}), 'deepa@example.com');
    await userEvent.click(panel.getByRole('button', {name: 'Save stylist'}));
    expect(await panel.findByText('Choose a branch.')).toBeInTheDocument();
  });

  it('locks a branch login to its own branch', async () => {
    await open(true, 'BRANCH');
    expect(screen.queryByRole('search')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', {name: 'Add stylist'}));
    const box = within(screen.getByRole('dialog', {name: 'Add stylist'})).getByRole('combobox', {name: 'Branch'});
    expect(box).toHaveValue('Adyar');
    expect(box).toHaveAttribute('readonly');
  });

  it('shows only the table without write permission', async () => {
    await open(false);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Add stylist'})).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Edit'})).not.toBeInTheDocument();
    expect(screen.queryByRole('group', {name: /Actions for/})).not.toBeInTheDocument();
  });
});
