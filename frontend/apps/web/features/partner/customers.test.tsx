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

const customer = (i: number) => ({id: crypto.randomUUID(), name: `Customer ${i}`, email: `c${i}@example.com`, appointment_count: 1, last_appointment_at: '2026-12-26T10:00:00+05:30'});
const many = (n: number) => Array.from({length: n}, (_, i) => customer(i));

async function open(rows: object[], query: Record<string, string> = {}) {
  const mod = moduleFor('TENANT_ADMIN', 'customers')!;
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission], display_name: 'Asha'}}, [mod.endpoint]: {body: rows}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug: 'customers', query}));
  return fetchMock;
}

describe('owner customers view', () => {
  it('shows each customer and keeps a deleted one', async () => {
    await open([customer(1), {id: crypto.randomUUID(), name: 'Deleted account', email: null, appointment_count: 1, last_appointment_at: '2026-12-27T15:00:00+05:30'}]);
    const table = within(screen.getByRole('table'));
    expect(table.getByText('Customer 1')).toBeInTheDocument();
    expect(table.getByText('Deleted account')).toBeInTheDocument();
  });

  it('offers a Next link when a full page of 50 comes back', async () => {
    await open(many(50));
    const next = screen.getByRole('link', {name: 'Next'});
    expect(next).toHaveAttribute('href', expect.stringContaining('cursor='));
  });

  it('disables Next when fewer than 50 come back', async () => {
    await open(many(49));
    expect(screen.queryByRole('link', {name: 'Next'})).not.toBeInTheDocument();
    expect(screen.getByText('Next')).toHaveAttribute('aria-disabled', 'true');
  });

  it('asks the backend for the next slice by offset', async () => {
    const next = screen.getByRole; // placeholder to keep lint calm
    const first = await open(many(50));
    const href = screen.getByRole('link', {name: 'Next'}).getAttribute('href')!;
    const cursor = new URL(href, 'http://x').searchParams.get('cursor')!;
    const fetchMock = await open(many(10), {cursor});
    const customersCall = fetchMock.mock.calls.map(([url]) => String(url)).find((url) => url.includes('CUSTOMERS'))!;
    expect(new URL(customersCall).searchParams.get('offset')).toBe('50');
    void first; void next;
  });
});
