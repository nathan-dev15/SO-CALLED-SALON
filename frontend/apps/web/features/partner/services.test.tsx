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
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', ''); this.querySelector<HTMLElement>('button,[href],input,select,textarea')?.focus();};
  d.close = function (this: HTMLDialogElement) {if (!this.hasAttribute('open')) return; this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const facial = {id: 's1', values: {name: 'Facial', price: 900, duration_minutes: 45, category: 'Skin'}};

async function open(slug: string, rows: object[], write = true) {
  const mod = moduleFor('TENANT_ADMIN', slug)!;
  const perms = [mod.permission, ...(write ? [mod.writePermission] : [])];
  stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: perms, display_name: 'Asha'}}, [mod.endpoint]: {body: {rows}}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug, query: {}}));
}

describe('owner services view', () => {
  it('shows each service: name, price as rupees, duration in minutes and category', async () => {
    await open('services', [facial]);
    const table = within(screen.getByRole('table'));
    expect(table.getByRole('cell', {name: 'Facial'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: '₹900'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: '45 min'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: 'Skin'})).toBeInTheDocument();
  });

  it('adds a service in a panel with the four fields and the five categories', async () => {
    await open('services', []);
    await userEvent.click(screen.getByRole('button', {name: 'Add service'}));
    const panel = within(screen.getByRole('dialog', {name: 'Add service'}));
    expect(panel.getByLabelText('name')).toBeInTheDocument();
    expect(panel.getByLabelText('price')).toBeInTheDocument();
    expect(panel.getByLabelText('duration minutes')).toBeInTheDocument();
    const options = within(panel.getByRole('combobox', {name: 'category'})).getAllByRole<HTMLOptionElement>('option').filter((o) => !o.disabled).map((o) => o.value);
    expect(options).toEqual(['Hair', 'Skin', 'Nails', 'Spa', 'Grooming']);
  });

  it('keeps the stored category when editing', async () => {
    await open('services', [facial]);
    await userEvent.click(screen.getByRole('button', {name: 'Edit'}));
    expect(within(screen.getByRole('dialog', {name: 'Edit service'})).getByRole('combobox', {name: 'category'})).toHaveValue('Skin');
  });

  it('keeps the typed values and shows the message when the save is refused', async () => {
    save.mockResolvedValueOnce('A service with this name already exists.');
    await open('services', []);
    await userEvent.click(screen.getByRole('button', {name: 'Add service'}));
    const panel = screen.getByRole('dialog', {name: 'Add service'});
    await userEvent.type(within(panel).getByLabelText('name'), 'Facial');
    await userEvent.type(within(panel).getByLabelText('price'), '900');
    await userEvent.type(within(panel).getByLabelText('duration minutes'), '45');
    await userEvent.selectOptions(within(panel).getByRole('combobox', {name: 'category'}), 'Skin');
    await userEvent.click(within(panel).getByRole('button', {name: 'Save'}));
    expect(await within(panel).findByText('A service with this name already exists.')).toBeInTheDocument();
    expect(within(panel).getByLabelText('name')).toHaveValue('Facial');
    expect(screen.getByRole('dialog', {name: 'Add service'})).toHaveAttribute('open');
  });

  it('closes the panel after a saved record', async () => {
    await open('services', []);
    await userEvent.click(screen.getByRole('button', {name: 'Add service'}));
    const panel = screen.getByRole('dialog', {name: 'Add service'});
    await userEvent.type(within(panel).getByLabelText('name'), 'Facial');
    await userEvent.type(within(panel).getByLabelText('price'), '900');
    await userEvent.type(within(panel).getByLabelText('duration minutes'), '45');
    await userEvent.selectOptions(within(panel).getByRole('combobox', {name: 'category'}), 'Skin');
    await userEvent.click(within(panel).getByRole('button', {name: 'Save'}));
    await vi.waitFor(() => expect(screen.queryByRole('dialog', {name: 'Add service'})).not.toBeInTheDocument());
  });

  it('offers no Add or Edit without write permission', async () => {
    await open('services', [facial], false);
    expect(screen.queryByRole('button', {name: 'Add service'})).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Edit'})).not.toBeInTheDocument();
  });
});
