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

describe('admin tenants screen (review cleanup)', () => {
  const salon = (id: string, status: string) => ({id, values: {name: `Salon ${id}`, city: 'City', area: 'Area', owner_email: `${id}@x.test`, status, owner_status: 'active'}});
  async function openTenants(query: Record<string, string>, rows: object[], next_cursor: string | null) {
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.tenants.read']}},
      SUPER_ADMIN_TENANTS_PATH: {body: {rows, next_cursor}},
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'tenants', query}));
    const call = fetchMock.mock.calls.find(([input]) => new URL(input as string | URL).pathname === '/SUPER_ADMIN_TENANTS_PATH');
    return new URL(call![0] as string | URL);
  }

  it('sends the status to the backend as a query param (not a client slice) and keeps Next page on the filtered view', async () => {
    const url = await openTenants({status: 'pending'}, [salon('s1', 'pending')], 'CUR');
    expect(url.searchParams.get('status')).toBe('pending');
    expect(url.searchParams.get('limit')).toBe('10');
    const next = screen.getByRole('link', {name: /Next/});
    expect(next.getAttribute('href')).toContain('status=pending');
    expect(next.getAttribute('href')).toContain('cursor=CUR');
  });

  it('sends no status param on the all view', async () => {
    const url = await openTenants({}, [salon('s1', 'pending')], null);
    expect(url.searchParams.get('status')).toBeNull();
    expect(screen.queryByRole('link', {name: /Next/})).not.toBeInTheDocument();
  });

  it('offers Add tenant and Manage to an admin who may write tenants', async () => {
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.tenants.read', 'super_admin.tenants.write']}},
      SUPER_ADMIN_TENANTS_PATH: {body: {rows: [salon('s1', 'pending')], total: 1}},
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'tenants', query: {}}));
    expect(screen.getByRole('link', {name: 'Add tenant'})).toHaveAttribute('href', '/dashboard/tenants/new');
    expect(screen.getByRole('button', {name: 'Manage'})).toBeInTheDocument();
    expect(screen.getByText('Showing 1–1 of 1 records')).toBeInTheDocument();
  });
});

describe('admin users screen (review cleanup)', () => {
  it('offers a Next page link that carries the search when the backend returns a cursor', async () => {
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.users.read']}},
      SUPER_ADMIN_USERS_PATH: {body: {rows: [{id: 'u1', values: {name: 'U1', email: 'u1@x.test', role: 'customer', status: 'active', created_at: '2026-12-01T00:00:00Z'}}], next_cursor: 'NEXT'}},
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'users', query: {search: 'rob'}}));
    const next = screen.getByRole('link', {name: 'Next page'});
    expect(next.getAttribute('href')).toContain('cursor=NEXT');
    expect(next.getAttribute('href')).toContain('search=rob');
  });
});
