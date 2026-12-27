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
const save = vi.hoisted(() => vi.fn(async () => 'Saved.'));
vi.mock('../management/actions', () => ({mutate: (..._a: unknown[]) => save()}));

beforeAll(() => {
  const d = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', '');};
  d.close = function (this: HTMLDialogElement) {if (!this.hasAttribute('open')) return; this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

async function open(rows: object[], write = true) {
  const mod = moduleFor('TENANT_ADMIN', 'branches')!;
  const perms = [mod.permission, ...(write ? [mod.writePermission] : [])];
  stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: perms, display_name: 'Asha'}}, [mod.endpoint]: {body: {rows}}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug: 'branches', query: {}}));
}

describe('owner branches view', () => {
  it('shows name, address and phone', async () => {
    await open([{id: 'b1', values: {name: 'Adyar', address: '1 Main Road', phone: '+91 90000 00000'}}]);
    const table = within(screen.getByRole('table'));
    expect(table.getByRole('cell', {name: 'Adyar'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: '1 Main Road'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: '+91 90000 00000'})).toBeInTheDocument();
  });

  it('adds a branch in a panel', async () => {
    await open([]);
    await userEvent.click(screen.getByRole('button', {name: 'Add branch'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add branch'}));
    expect(panel.getByLabelText('name')).toBeInTheDocument();
    expect(panel.getByLabelText('address')).toBeInTheDocument();
    expect(panel.getByLabelText('phone')).toBeInTheDocument();
  });

  it('offers no Add or Edit without write permission', async () => {
    await open([{id: 'b1', values: {name: 'Adyar', address: '1 Main Road', phone: ''}}], false);
    expect(screen.queryByRole('button', {name: 'Add branch'})).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Edit'})).not.toBeInTheDocument();
  });
});
