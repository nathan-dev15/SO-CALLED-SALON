import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {ManagementPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const push = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  usePathname: () => '/dashboard/plans',
  useRouter: () => ({push, replace: vi.fn()}),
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

// A plan row as GET /api/v1/admin/plans sends it: the price is a text.
const plan = (id: string, billing_interval: string, price = '999.00', active = true) =>
  ({id, values: {name: `Plan ${id}`, description: 'All core features', price, billing_interval, active, salons: 1}});

async function openPlans(rows: object[], permissions = ['super_admin.plans.read', 'super_admin.plans.write']) {
  const fetchMock = stubBackend({
    SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions}},
    SUPER_ADMIN_PLANS_PATH: {body: {rows}},
  });
  render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'plans', query: {}}));
  return fetchMock;
}
const card = (name: string) => within(screen.getByRole('heading', {name}).closest('li')!);

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('admin plans screen', () => {
  const rows = [plan('max', 'yearly', '2499.00'), plan('basic', 'quarterly', '0.00'), plan('old', 'yearly', '10.00', false), plan('pro', 'half_yearly', '1499.00')];

  it('shows each plan as a card, shortest first, and marks the longest term on offer', async () => {
    await openPlans(rows);
    expect(screen.getAllByRole('heading', {level: 2}).map((h) => h.textContent).filter((text) => text?.startsWith('Plan '))).toEqual(['Plan basic', 'Plan pro', 'Plan max', 'Plan old']);
    expect(card('Plan basic').getByText('Free')).toBeInTheDocument();
    expect(card('Plan basic').getByText('3 months')).toBeInTheDocument();
    expect(card('Plan pro').getByText('₹1,499')).toBeInTheDocument();
    expect(card('Plan pro').getByText('6 months · total price')).toBeInTheDocument();
    expect(card('Plan max').getByText('Longest term')).toBeInTheDocument();
    expect(card('Plan old').getByText('Retired')).toBeInTheDocument();
    expect(card('Plan old').queryByText('Longest term')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', {name: 'One platform. Three ways to get started.'})).toBeInTheDocument();
  });

  it('asks the backend for retired plans too', async () => {
    const fetchMock = await openPlans(rows);
    const urls = fetchMock.mock.calls.map(([input]) => new URL(input as string | URL));
    expect(urls.find((url) => url.pathname === '/SUPER_ADMIN_PLANS_PATH')!.searchParams.get('include_inactive')).toBe('true');
  });

  it('opens a pop-up filled with the plan, and Cancel closes it', async () => {
    await openPlans(rows);
    await userEvent.click(screen.getByRole('button', {name: 'Edit plan: Plan pro'}));
    const dialog = within(screen.getByRole('dialog', {name: 'Edit Plan pro'}));
    expect(screen.getByRole('dialog', {name: 'Edit Plan pro'})).toHaveClass('ui-modal');
    expect(dialog.getByLabelText('Term')).toHaveValue('half_yearly');
    expect(dialog.getByLabelText('Short description')).toHaveValue('All core features');
    expect(dialog.getByLabelText('Status')).toHaveValue('true');
    await userEvent.click(dialog.getByRole('button', {name: 'Cancel'}));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('offers a new plan every term and no status', async () => {
    await openPlans([]);
    expect(screen.getByRole('heading', {name: 'No plans yet.'})).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', {name: 'Add plan'}));
    const dialog = within(screen.getByRole('dialog', {name: 'Add a plan'}));
    expect(dialog.getAllByRole('option').map((option) => option.textContent)).toEqual(['1 month', '3 months', '6 months', '12 months']);
    expect(dialog.queryByLabelText('Status')).not.toBeInTheDocument();
  });

  it('shows a read-only admin no way to add or edit', async () => {
    await openPlans(rows, ['super_admin.plans.read']);
    expect(screen.queryByRole('button', {name: /Add plan|Edit plan/})).not.toBeInTheDocument();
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

describe('admin settings screen', () => {
  async function openSettings(reply: {body: unknown; status?: number}) {
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.settings.read', 'super_admin.settings.write']}},
      SUPER_ADMIN_SETTINGS_PATH: reply,
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'settings', query: {}}));
  }

  it('shows the two groups under one heading', async () => {
    await openSettings({body: {rows: [{id: 'platform', values: {booking_hold_minutes: 15, max_sessions: 5, home_theme_accent: '#d9f76e', home_hero_style: 'light', home_snow_enabled: false}}]}});
    expect(screen.getByRole('heading', {level: 1, name: 'System configuration'})).toBeInTheDocument();
    for (const name of ['Booking and sign-in', 'Home page']) expect(screen.getByRole('heading', {level: 2, name})).toBeInTheDocument();
  });

  it('tells a missing settings row from an outage', async () => {
    await openSettings({body: {}, status: 404});
    expect(screen.getByRole('alert')).toHaveTextContent('not been initialised');
  });

  it('says the service is unavailable when the read fails', async () => {
    await openSettings({body: {}, status: 500});
    expect(screen.getByRole('alert')).toHaveTextContent('Service unavailable');
  });
});

describe('admin audit logs pages', () => {
  const event = (id: number) => ({id: String(id), values: {actor: 'Root', action: 'tenant.created', target: 'tenant', created_at: '2026-12-20T10:00:00+00:00', changes: ''}});
  async function openAudit(query: Record<string, string>, body: {rows?: object[]; total?: number} = {}) {
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.audit.read']}},
      SUPER_ADMIN_AUDIT_PATH: {body: {rows: Array.from({length: 10}, (_, i) => event(i)), total: 95, ...body}},
    });
    render(await ManagementPage({role: 'SUPER_ADMIN', slug: 'audit', query}));
    return fetchMock.mock.calls.map(([input]) => new URL(input as string | URL)).filter((url) => url.pathname === '/SUPER_ADMIN_AUDIT_PATH');
  }
  const offset = (url: URL) => Buffer.from(url.searchParams.get('cursor')!, 'base64url').toString();
  const pages = () => within(screen.getByRole('navigation', {name: 'Pages'}));

  it('shows ten events and numbered pages', async () => {
    const [url] = await openAudit({});
    expect(url!.searchParams.get('limit')).toBe('10');
    expect(url!.searchParams.get('cursor')).toBeNull();
    expect(pages().getByText('Showing 1–10 of 95')).toBeInTheDocument();
    expect(pages().getByRole('link', {name: 'Page 1'})).toHaveAttribute('aria-current', 'page');
    expect(pages().getByRole('link', {name: 'Page 10'})).toHaveAttribute('href', '/dashboard/audit?page=10');
    expect(pages().getByRole('link', {name: 'Next'})).toHaveAttribute('href', '/dashboard/audit?page=2');
    expect(pages().getByRole('button', {name: 'Previous'})).toBeDisabled();
  });

  it('keeps the date range and rows per page from page to page', async () => {
    const [url] = await openAudit({from: '2026-12-01', per: '20', page: '3'});
    expect(offset(url!)).toBe('40');
    expect(url!.searchParams.get('from')).toBe('2026-12-01');
    expect(pages().getByRole('link', {name: 'Previous'})).toHaveAttribute('href', '/dashboard/audit?from=2026-12-01&per=20&page=2');
    await userEvent.selectOptions(pages().getByRole('combobox', {name: 'Rows per page'}), '50');
    expect(push).toHaveBeenCalledWith('/dashboard/audit?from=2026-12-01&per=50', {scroll: false});
  });

  it('shows the last page when asked for one past the end', async () => {
    const calls = await openAudit({page: '99'}, {rows: [], total: 95});
    expect(calls).toHaveLength(2);
    expect(offset(calls[1]!)).toBe('90');
  });

  it('draws no pager when there is nothing to list', async () => {
    await openAudit({}, {rows: [], total: 0});
    expect(screen.queryByRole('navigation', {name: 'Pages'})).not.toBeInTheDocument();
  });
});
