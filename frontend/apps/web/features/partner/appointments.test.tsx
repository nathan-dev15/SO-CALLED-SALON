import {render, screen, within} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor} from '../management/config';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const base = (over: object) => ({id: crypto.randomUUID(), starts_at: '2026-12-26T10:00:00+05:30', ends_at: '2026-12-26T11:30:00+05:30', status: 'confirmed', total: '1300.00', currency: 'INR', stylist_name: 'Asha', customer_name: 'Meena Raman', customer_email: 'meena@example.com', services: ['Haircut', 'Colour'], ...over});
const pastConfirmed = base({status: 'confirmed', starts_at: '2020-01-01T10:00:00+05:30', ends_at: '2020-01-01T11:00:00+05:30', customer_name: 'Deleted account', customer_email: null, services: ['Haircut']});
const futureConfirmed = base({status: 'confirmed', starts_at: '2099-01-01T10:00:00+05:30', ends_at: '2099-01-01T11:00:00+05:30'});
const completed = base({status: 'completed'});

async function open(rows: object[], write = true) {
  const mod = moduleFor('TENANT_ADMIN', 'appointments')!;
  stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission, ...(write ? [mod.writePermission] : [])], display_name: 'Asha'}}, [mod.endpoint]: {body: rows}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug: 'appointments', query: {}}));
}

describe('owner appointments view', () => {
  it('shows the date, customer, status word and total for each appointment', async () => {
    await open([base({})]);
    const table = within(screen.getByRole('table'));
    expect(table.getByText(/26 Dec 2026/)).toBeInTheDocument();
    expect(table.getByText('Meena Raman')).toBeInTheDocument();
    expect(table.getByText('Confirmed')).toBeInTheDocument();
    expect(table.getByText('₹1,300')).toBeInTheDocument();
  });

  it('keeps a deleted customer in the list', async () => {
    await open([pastConfirmed]);
    expect(screen.getByText('Deleted account')).toBeInTheDocument();
  });

  it('offers Mark complete and No show only on a confirmed appointment that has ended', async () => {
    await open([pastConfirmed, futureConfirmed, completed]);
    expect(screen.getAllByRole('button', {name: 'Mark complete'})).toHaveLength(1);
    expect(screen.getAllByRole('button', {name: 'No show'})).toHaveLength(1);
  });

  it('offers no outcome buttons without write permission', async () => {
    await open([pastConfirmed], false);
    expect(screen.queryByRole('button', {name: 'Mark complete'})).not.toBeInTheDocument();
  });
});
