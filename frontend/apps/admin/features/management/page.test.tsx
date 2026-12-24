import {render, screen, within} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {ManagementPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

// A plan row as GET /api/v1/admin/plans sends it: the price is a text, the interval is "monthly" or "yearly".
const plan = (id: string, billing_interval: string) => ({id, values: {name: `Plan ${id}`, price: '999.00', billing_interval}});

async function openPlans(rows: object[]) {
  stubBackend({
    SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.plans.read', 'super_admin.plans.write']}},
    SUPER_ADMIN_PLANS_PATH: {body: {rows}},
  });
  render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'plans', query: {}}));
}

const intervals = () => screen.getAllByRole('combobox', {name: 'billing interval'});

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('admin plans screen', () => {
  it('offers only monthly and yearly for the billing interval, starting on monthly', async () => {
    await openPlans([]);
    const [add] = intervals();
    expect(
      within(add)
        .getAllByRole<HTMLOptionElement>('option')
        .filter((option) => !option.disabled)
        .map((option) => option.value),
    ).toEqual(['monthly', 'yearly']);
    expect(add).toHaveValue('monthly');
    expect(add).toBeRequired();
  });

  it('keeps the plan name free text', async () => {
    await openPlans([]);
    expect(screen.getByRole('textbox', {name: 'name'})).toBeInTheDocument();
    expect(screen.queryByRole('combobox', {name: 'name'})).not.toBeInTheDocument();
  });

  it('shows the stored interval on the edit form of each plan', async () => {
    await openPlans([plan('p1', 'monthly'), plan('p2', 'yearly')]);
    const [add, first, second] = intervals();
    expect(add).toHaveValue('monthly');
    expect(first).toHaveValue('monthly');
    expect(second).toHaveValue('yearly');
  });

  it('asks again on the edit form of a plan whose stored interval is neither (it is never replaced silently)', async () => {
    await openPlans([plan('p1', 'month')]);
    const [add, edit] = intervals();
    expect(add).toHaveValue('monthly');
    expect(edit).toHaveValue('');
    expect(edit).toBeRequired();
  });
});
