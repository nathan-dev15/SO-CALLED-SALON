import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {ManagementPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  usePathname: () => '/dashboard/plans',
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

// jsdom knows <dialog> but implements none of its behaviour; stand in for the browser (packages/ui/drawer.test.tsx).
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

// A plan row as GET /api/v1/admin/plans sends it: the price is a text, the interval is "monthly" or "yearly".
const plan = (id: string, billing_interval: string) => ({id, values: {name: `Plan ${id}`, price: '999.00', billing_interval, active: true, salons: 0}});

async function openPlans(rows: object[]) {
  stubBackend({
    SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.plans.read', 'super_admin.plans.write']}},
    SUPER_ADMIN_PLANS_PATH: {body: {rows}},
  });
  render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'plans', query: {}}));
}

const openEditDrawer = async (name: string) => {
  const row = screen.getByRole('row', {name: new RegExp(name)});
  await userEvent.click(within(row).getByRole('button', {name: 'Edit'}));
  return within(screen.getByRole('dialog', {name: `Edit ${name}`}));
};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('admin plans screen', () => {
  it('offers only monthly and yearly for the billing interval of a new plan, starting on monthly', async () => {
    await openPlans([]);
    const add = screen.getByRole('combobox', {name: 'billing interval'});
    expect(
      within(add)
        .getAllByRole<HTMLOptionElement>('option')
        .filter((option) => !option.disabled)
        .map((option) => option.value),
    ).toEqual(['monthly', 'yearly']);
    expect(add).toHaveValue('monthly');
    expect(add).toBeRequired();
  });

  it('keeps the new plan name free text', async () => {
    await openPlans([]);
    expect(screen.getByRole('textbox', {name: 'name'})).toBeInTheDocument();
    expect(screen.queryByRole('combobox', {name: 'name'})).not.toBeInTheDocument();
  });

  it('shows the stored interval on the edit drawer of each plan', async () => {
    await openPlans([plan('p1', 'monthly'), plan('p2', 'yearly')]);
    expect((await openEditDrawer('Plan p1')).getByRole('combobox', {name: 'billing interval'})).toHaveValue('monthly');
    expect((await openEditDrawer('Plan p2')).getByRole('combobox', {name: 'billing interval'})).toHaveValue('yearly');
  });

  it('asks again on the edit drawer of a plan whose stored interval is neither (it is never replaced silently)', async () => {
    await openPlans([plan('p1', 'month')]);
    const edit = (await openEditDrawer('Plan p1')).getByRole('combobox', {name: 'billing interval'});
    expect(edit).toHaveValue('');
    expect(edit).toBeRequired();
  });

  it('shows a named empty state, not a bare row, when there are no plans', async () => {
    await openPlans([]);
    expect(screen.getByText('No plans yet.')).toBeInTheDocument();
  });
});
