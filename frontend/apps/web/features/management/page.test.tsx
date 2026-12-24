import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {ownerAppointments, ownerCustomers} from '../../../../test/backend-rows';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor, modules} from './config';
import {ManagementPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

type Row = {id: string; values: Record<string, string | number | null>};

async function open(role: string, slug: string, rows: Row[]) {
  const mod = moduleFor(role, slug)!;
  stubBackend({
    SESSION_ENDPOINT: {body: {role, permissions: [mod.permission, mod.writePermission]}},
    [mod.endpoint]: {body: {rows}},
  });
  render(await ManagementPage({role, slug, query: {}}));
}

const choices = (label: string) =>
  within(screen.getByRole('combobox', {name: label}))
    .getAllByRole<HTMLOptionElement>('option')
    .filter(option => !option.disabled)
    .map(option => option.value);

const facial = {name: 'Facial', price: 900, duration_minutes: 45};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe.each([
  ['TENANT_ADMIN', 'salon'],
  ['STYLIST', 'profile'],
])('%s %s screen', (role, slug) => {
  it('offers only an edit form for the stored record', async () => {
    await open(role, slug, [{id: '1', values: {name: 'Asha', address: '1 Main Road', phone: '9000000000'}}]);
    expect(screen.getByRole('heading', {name: 'Edit record'})).toBeInTheDocument();
    expect(screen.queryByRole('heading', {name: 'Add record'})).not.toBeInTheDocument();
  });

  it('shows the empty state without any form when nothing is stored', async () => {
    await open(role, slug, []);
    expect(screen.getByText('No records found.')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Save'})).not.toBeInTheDocument();
  });
});

describe('list screens', () => {
  it('keeps the add form', async () => {
    await open('TENANT_ADMIN', 'services', []);
    expect(screen.getByRole('heading', {name: 'Add record'})).toBeInTheDocument();
  });

  it('asks for one of the five marketplace categories on services', async () => {
    await open('TENANT_ADMIN', 'services', []);
    expect(choices('category')).toEqual(['Hair', 'Skin', 'Nails', 'Spa', 'Grooming']);
    expect(screen.getByRole('combobox', {name: 'category'})).toBeRequired();
  });

  it('keeps the stored category on the edit form of a service', async () => {
    await open('TENANT_ADMIN', 'services', [{id: '1', values: {...facial, category: 'Skin'}}]);
    const [add, edit] = screen.getAllByRole('combobox', {name: 'category'});
    expect(add).toHaveValue('');
    expect(edit).toHaveValue('Skin');
  });

  it('shows categories without any form, even with the write permission', async () => {
    await open('TENANT_ADMIN', 'categories', [{id: '1', values: {name: 'Hair', description: 'Cuts'}}]);
    expect(screen.getByRole('cell', {name: 'Cuts'})).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Save'})).not.toBeInTheDocument();
  });

  it.each([
    ['TENANT_ADMIN', 'working-hours'],
    ['STYLIST', 'availability'],
  ])('offers the weekdays on %s %s', async (role, slug) => {
    await open(role, slug, []);
    expect(choices('day')).toEqual(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']);
  });
});

describe('staff screen', () => {
  const permissions = ['tenant_admin.staff.read', 'tenant_admin.staff.write', 'tenant_admin.services.read'];
  beforeEach(() => {
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions}}, TENANT_ADMIN_SERVICES_PATH: {body: {rows: []}}});
  });

  it('is not found, even with the staff permissions', async () => {
    await expect(ManagementPage({role: 'TENANT_ADMIN', slug: 'staff', query: {}})).rejects.toThrow('NOT_FOUND');
  });

  it('is not linked from the menu', async () => {
    render(await ManagementPage({role: 'TENANT_ADMIN', slug: 'services', query: {}}));
    expect(screen.getAllByRole('link', {name: 'Services'}).length).toBeGreaterThan(0);
    expect(screen.queryByRole('link', {name: /staff/i})).not.toBeInTheDocument();
  });
});

describe('service category from the backend', () => {
  it.each([null, ''])('asks for a choice when the stored category is %j', async category => {
    await open('TENANT_ADMIN', 'services', [{id: '1', values: {...facial, category}}]);
    const [, edit] = screen.getAllByRole('combobox', {name: 'category'});
    expect(edit).toHaveValue('');
    expect(edit).toBeRequired();
  });
});

describe('empty list and failed load', () => {
  const failed = 'Service unavailable or invalid response. No live data displayed.';

  it('says there are no records for an empty list', async () => {
    await open('TENANT_ADMIN', 'holidays', []);
    expect(screen.getByText('No records found.')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each([
    ['the backend fails', {body: {}, status: 503}],
    ['the list is missing from the response', {body: {}}],
    ['a row has the wrong shape', {body: {rows: [{id: '1', values: {...facial, price: '900', category: 'Skin'}}]}}],
  ])('shows an error, not an empty list, when %s', async (_label, reply) => {
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: ['tenant_admin.services.read', 'tenant_admin.services.write']}},
      TENANT_ADMIN_SERVICES_PATH: reply,
    });
    render(await ManagementPage({role: 'TENANT_ADMIN', slug: 'services', query: {}}));
    expect(screen.getByRole('alert')).toHaveTextContent(failed);
    expect(screen.queryByText('No records found.')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Save'})).not.toBeInTheDocument();
  });
});

describe('owner list screens with the answers of the real backend', () => {
  // Bare arrays of flat rows, every field of the response model present.
  async function openOwnerList(slug: string, body: unknown) {
    const mod = moduleFor('TENANT_ADMIN', slug)!;
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission]}}, [mod.endpoint]: {body}});
    render(await ManagementPage({role: 'TENANT_ADMIN', slug, query: {}}));
  }

  it('shows every appointment, with its services, and no error', async () => {
    await openOwnerList('appointments', ownerAppointments);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    const table = within(screen.getByRole('table'));
    expect(table.getAllByRole('row')).toHaveLength(1 + ownerAppointments.length);
    expect(table.getByRole('cell', {name: 'Haircut, Colour'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: 'Haircut'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: 'Deleted account'})).toBeInTheDocument();
  });

  it('shows every customer, also one who deleted the account, and no error', async () => {
    await openOwnerList('customers', ownerCustomers);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    const table = within(screen.getByRole('table'));
    expect(table.getAllByRole('row')).toHaveLength(1 + ownerCustomers.length);
    expect(table.getByRole('cell', {name: 'Meena Raman'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: 'meena@example.com'})).toBeInTheDocument();
    expect(table.getByRole('cell', {name: 'Deleted account'})).toBeInTheDocument();
  });
});

describe('a refused save keeps what was typed', () => {
  async function openServices(writeStatus: number) {
    const permissions = ['tenant_admin.services.read', 'tenant_admin.services.write'];
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions}}, TENANT_ADMIN_SERVICES_PATH: {body: {rows: []}}});
    render(await ManagementPage({role: 'TENANT_ADMIN', slug: 'services', query: {}}));
    // The list has loaded; from here the backend refuses the write.
    fetchMock.mockImplementation(async input =>
      new URL(String(input)).pathname === '/SESSION_ENDPOINT'
        ? Response.json({role: 'TENANT_ADMIN', permissions})
        : Response.json({error: {code: 'refused', message: 'backend text', request_id: 'r'}}, {status: writeStatus}),
    );
  }

  it.each([
    [409, 'A service with this name already exists.'],
    [422, 'The server did not accept these values. Check them and try again.'],
    [503, 'Service unavailable.'],
  ])('after a %i', async (status, message) => {
    await openServices(status);
    await userEvent.type(screen.getByLabelText('name'), 'Haircut');
    await userEvent.type(screen.getByLabelText('price'), '500');
    await userEvent.type(screen.getByLabelText('duration minutes'), '30');
    await userEvent.selectOptions(screen.getByRole('combobox', {name: 'category'}), 'Hair');
    await userEvent.click(screen.getByRole('button', {name: 'Save'}));

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByLabelText('name')).toHaveValue('Haircut');
    expect(screen.getByLabelText('price')).toHaveValue(500);
    expect(screen.getByLabelText('duration minutes')).toHaveValue(30);
    expect(screen.getByRole('combobox', {name: 'category'})).toHaveValue('Hair');
    expect(screen.queryByText('backend text')).not.toBeInTheDocument();
  });
});

describe('screens that do not exist', () => {
  it.each([
    ['TENANT_ADMIN', 'secrets'],
    ['TENANT_ADMIN', 'constructor'],
    ['STYLIST', 'secrets'],
    ['STYLIST', 'salon'],
  ])('%s %s is not found and reads no data, even with the permission', async (role, slug) => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role, permissions: [`${role.toLowerCase()}.${slug}.read`]}}});
    await expect(ManagementPage({role, slug, query: {}})).rejects.toThrow('NOT_FOUND');
    const paths = fetchMock.mock.calls.map(([url]) => new URL(String(url)).pathname);
    expect(paths.filter(path => path !== '/SESSION_ENDPOINT')).toEqual([]);
  });

});

describe('the portal menus', () => {
  it.each([
    [
      'TENANT_ADMIN',
      'salon',
      ['/partner/dashboard', '/partner/salon', '/partner/branches', '/partner/categories', '/partner/services', '/partner/stylists', '/partner/working-hours', '/partner/holidays', '/partner/stylist-day-off', '/partner/customers', '/partner/subscriptions', '/partner/appointments', '/partner/calendar', '/partner/stylist-calendar'],
    ],
    ['STYLIST', 'availability', ['/stylist/dashboard', '/stylist/appointments', '/stylist/calendar', '/stylist/availability', '/stylist/day-off', '/stylist/profile']],
  ] as const)('the %s menu lists every released screen', async (role, slug, links) => {
    const permissions = Object.entries(modules[role]).map(([, mod]) => mod.permission);
    stubBackend({
      SESSION_ENDPOINT: {body: {role, permissions}},
      [moduleFor(role, slug)!.endpoint]: {body: {rows: []}},
    });
    render(await ManagementPage({role, slug, query: {}}));
    expect(screen.getAllByRole('link').map(link => link.getAttribute('href'))).toEqual(links);
  });
});

describe('suspended salon banner', () => {
  const headline = 'This salon is suspended.';
  const banner = () => screen.getByText(headline).closest('[role="alert"]');
  const subscription = (subscription_status: string) => ({rows: [{id: 'sub', values: {subscription_status}}]});

  /** `plan` is what the owner's subscription endpoint says; a stylist's page must never ask it. */
  async function openAs(role: 'STYLIST' | 'TENANT_ADMIN', slug: string, {session = {}, plan = 'suspended'}: {session?: object; plan?: string} = {}) {
    const mod = moduleFor(role, slug)!;
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role, permissions: [mod.permission, mod.writePermission], ...session}},
      [mod.endpoint]: {body: {rows: [], metrics: [], events: []}},
      TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: subscription(plan)},
    });
    render(await ManagementPage({role, slug, query: {}}));
    return fetchMock.mock.calls.map(([url]) => new URL(String(url)).pathname);
  }

  describe('for a stylist', () => {
    it.each(['dashboard', 'appointments', 'calendar', 'availability', 'profile'])('warns on the %s screen when the session says the salon is suspended', async slug => {
      await openAs('STYLIST', slug, {session: {salon_status: 'suspended'}});
      expect(banner()).toHaveTextContent('This salon is suspended. Bookings are paused.');
      expect(banner()).toHaveTextContent('Please contact the salon owner for details.');
      expect(banner()).not.toHaveTextContent(/support|platform team/i);
      expect(screen.getByRole('main')).toContainElement(banner() as HTMLElement);
      expect(screen.getByRole('heading', {level: 1})).toBeInTheDocument(); // the screen itself still loads
    });

    it.each([
      ['active', {salon_status: 'active'}],
      ['null', {salon_status: null}],
      ['absent', {}],
    ])('shows nothing when the salon status is %s', async (_label, session) => {
      await openAs('STYLIST', 'availability', {session});
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
    });

    it('takes the status from the session alone: the owner\'s subscription is neither read nor believed', async () => {
      const calls = await openAs('STYLIST', 'availability', {session: {salon_status: 'active'}, plan: 'suspended'});
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
      expect(calls.filter(path => path !== '/SESSION_ENDPOINT')).toEqual(['/STYLIST_AVAILABILITY_PATH']);
    });
  });

  describe('for an owner, which is unchanged', () => {
    it('still shows the owner wording while the subscription says suspended', async () => {
      const calls = await openAs('TENANT_ADMIN', 'salon', {plan: 'suspended'});
      expect(banner()).toHaveTextContent('until the platform team reinstates it. Contact support if you did not expect this.');
      expect(banner()).not.toHaveTextContent(/salon owner/i);
      expect(calls).toContain('/TENANT_ADMIN_SUBSCRIPTIONS_PATH');
    });

    it('shows nothing for an active salon', async () => {
      await openAs('TENANT_ADMIN', 'salon', {plan: 'active'});
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
    });

    it('takes no notice of a salon status on the session: the subscription alone decides', async () => {
      await openAs('TENANT_ADMIN', 'salon', {session: {salon_status: 'suspended'}, plan: 'active'});
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
    });
  });
});
