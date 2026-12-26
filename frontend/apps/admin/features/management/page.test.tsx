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
  useRouter: () => ({push: vi.fn(), replace: vi.fn()}),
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

describe('admin tenants screen', () => {
  const salon = (id: string, status: string) => ({id, values: {name: `Salon ${id}`, city: 'City', area: 'Area', owner_email: `${id}@x.test`, status, owner_status: 'active'}});
  async function openTenants(query: Record<string, string | string[]>, {permissions = ['super_admin.tenants.read'], body = {} as object} = {}) {
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}},
      SUPER_ADMIN_TENANTS_PATH: {body: {rows: [salon('s1', 'pending')], total: 1, all_total: 3, options: {}, ...body}},
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'tenants', query}));
    return fetchMock.mock.calls.map(([input]) => new URL(input as string | URL)).filter((url) => url.pathname === '/SUPER_ADMIN_TENANTS_PATH');
  }

  it('sends the search, filters, sort and page to the backend', async () => {
    const [url] = await openTenants({search: 'noir', status: ['pending', 'closed'], city: 'Chennai', plan: '', sort: 'name', dir: 'desc', per: '20', page: '2'});
    expect(url!.searchParams.getAll('status')).toEqual(['pending', 'closed']);
    expect(Object.fromEntries(url!.searchParams)).toMatchObject({search: 'noir', city: 'Chennai', plan: '', sort: 'name', desc: 'true', limit: '20'});
    expect(Buffer.from(url!.searchParams.get('cursor')!, 'base64url').toString()).toBe('20');
    expect(screen.getByText('1 of 3 tenants')).toBeInTheDocument();
  });

  it('shows the last page when asked for one past the end', async () => {
    const calls = await openTenants({page: '9'}, {body: {rows: [], total: 12}});
    expect(calls).toHaveLength(2);
    expect(Buffer.from(calls[1]!.searchParams.get('cursor')!, 'base64url').toString()).toBe('10');
  });

  it('offers Add tenant and Manage only to an admin who may write tenants', async () => {
    await openTenants({}, {permissions: ['super_admin.tenants.read', 'super_admin.tenants.write']});
    expect(screen.getByRole('link', {name: 'Add tenant'})).toHaveAttribute('href', '/dashboard/tenants/new');
    expect(screen.getByRole('button', {name: 'Manage Salon s1'})).toBeInTheDocument();
  });

  it('offers a read-only admin neither', async () => {
    await openTenants({});
    expect(screen.queryByRole('link', {name: 'Add tenant'})).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Manage Salon s1'})).not.toBeInTheDocument();
  });

  it('says the service is unavailable rather than show a wrong list', async () => {
    await openTenants({}, {body: {rows: 'nonsense'}});
    expect(screen.getByRole('alert')).toHaveTextContent('Service unavailable');
  });
});

describe('admin categories, users and stylists screens', () => {
  async function open(slug: string, endpoint: string, permissions: string[], query: Record<string, string> = {}) {
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}},
      [endpoint]: {body: {rows: [], total: 0, all_total: 0, options: {}}},
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug, query}));
    return fetchMock.mock.calls.map(([input]) => new URL(input as string | URL)).filter((url) => url.pathname === `/${endpoint}`);
  }

  it('sends the users filters to the backend and drops what it would refuse', async () => {
    const [url] = await open('users', 'SUPER_ADMIN_USERS_PATH', ['super_admin.users.read'], {search: 'rob', role: 'CUSTOMER', status: 'nonsense'});
    expect(Object.fromEntries(url!.searchParams)).toEqual({limit: '10', sort: 'recent', search: 'rob', role: 'CUSTOMER'});
  });

  it('offers Add category only to an admin who may write categories', async () => {
    await open('categories', 'SUPER_ADMIN_CATEGORIES_PATH', ['super_admin.categories.read', 'super_admin.categories.write']);
    expect(screen.getByRole('button', {name: 'Add category'})).toBeInTheDocument();
  });

  it('lists stylists with no way to add one', async () => {
    const [url] = await open('stylists', 'SUPER_ADMIN_STYLISTS_PATH', ['super_admin.tenants.read'], {salon: 'Lime Studio'});
    expect(url!.searchParams.get('salon')).toBe('Lime Studio');
    expect(screen.getByRole('heading', {name: 'No stylists yet.'})).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: /Add/})).not.toBeInTheDocument();
  });
});
