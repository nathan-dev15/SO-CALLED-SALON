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
vi.mock('../management/actions', () => ({mutate: (..._a: unknown[]) => Promise.resolve('Saved.')}));
vi.mock('../account/delete-account-panel', () => ({DeleteAccountPanel: () => <div>Close my account</div>}));

beforeAll(() => {
  const d = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', '');};
  d.close = function (this: HTMLDialogElement) {this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

async function open(slug: string, body: unknown, write = true) {
  const mod = moduleFor('TENANT_ADMIN', slug)!;
  // Don't re-stub the subscriptions endpoint when it is the screen under test (salonSuspended reads it too).
  const extra: Record<string, {body: unknown}> = slug === 'subscriptions' ? {} : {TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}};
  stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission, ...(write ? [mod.writePermission] : [])], display_name: 'Asha'}}, [mod.endpoint]: {body}, ...extra});
  render(await PartnerPage({slug, query: {}}));
}

describe('owner overview', () => {
  it('shows the figures as cards', async () => {
    await open('dashboard', {today_count: 3, next_7_days_count: 8, month_completed: 12, month_cancelled: 1, month_no_show: 0, month_booked_value: 45000});
    expect(screen.getByText("Today's appointments")).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
  });
});

describe('owner subscription', () => {
  it('shows the plan tiles', async () => {
    await open('subscriptions', {rows: [{id: 'sub', values: {plan_name: 'Pro', price: 999, billing_interval: 'monthly', subscription_status: 'active'}}]});
    expect(screen.getByText('Pro')).toBeInTheDocument();
  });
  it('shows an empty state with no plan', async () => {
    await open('subscriptions', {rows: []});
    expect(screen.getByText('No active subscription')).toBeInTheDocument();
  });
});

describe('owner salon profile', () => {
  it('shows the details with Edit and the close-account panel', async () => {
    await open('salon', {rows: [{id: '1', values: {name: 'Asha Salon', address: '1 Main Road', phone: '+91 90000 00000'}}]});
    expect(screen.getByText('Asha Salon')).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Edit salon profile'})).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Add record'})).not.toBeInTheDocument();
    expect(screen.getByText('Close my account')).toBeInTheDocument();
  });
});

describe('owner categories', () => {
  it('shows a read-only table with no form', async () => {
    await open('categories', {rows: [{id: '1', values: {name: 'Hair', description: 'Cuts'}}]});
    expect(screen.getByRole('cell', {name: 'Cuts'})).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: /add/i})).not.toBeInTheDocument();
  });
});

describe('owner working hours and holidays', () => {
  it('adds working hours in a panel', async () => {
    await open('working-hours', {rows: []});
    await userEvent.click(screen.getByRole('button', {name: 'Add hours'}));
    expect(within(screen.getByRole('dialog', {name: 'Add hours'})).getByRole('combobox', {name: 'day'})).toBeInTheDocument();
  });
  it('adds a holiday in a panel', async () => {
    await open('holidays', {rows: []});
    await userEvent.click(screen.getByRole('button', {name: 'Add holiday'}));
    expect(within(screen.getByRole('dialog', {name: 'Add holiday'})).getByLabelText('name')).toBeInTheDocument();
  });
});

describe('the suspended banner', () => {
  it('shows on an owner screen when the salon is suspended', async () => {
    const mod = moduleFor('TENANT_ADMIN', 'categories')!;
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission], display_name: 'Asha'}}, [mod.endpoint]: {body: {rows: []}}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'suspended'}}]}}});
    render(await PartnerPage({slug: 'categories', query: {}}));
    expect(screen.getByText('This salon is suspended.')).toBeInTheDocument();
  });
});
