import {render, screen} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Layout from '../../app/partner/(console)/layout';
import {ownerNav} from './nav';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/partner/services', redirect: vi.fn(), notFound: vi.fn()}));

const all = ['salon', 'branches', 'categories', 'services', 'stylists', 'working-hours', 'holidays', 'stylist-day-off', 'dashboard', 'appointments', 'calendar', 'stylist-calendar', 'customers', 'subscriptions'].map((slug) => `tenant_admin.${slug}.read`);

beforeEach(() => {
  jar.get.mockImplementation((name: string) => (name === 'console-menu' ? undefined : {value: 'test-token'}));
});

async function open(session: object | null) {
  if (session === null) jar.get.mockReturnValue(undefined);
  stubBackend({SESSION_ENDPOINT: {body: session ?? {}}});
  render(await Layout({children: <p>Screen</p>}));
}

describe('ownerNav', () => {
  it('groups every released screen', () => {
    const groups = ownerNav(all);
    expect(groups.map((g) => g.label)).toEqual(['Home', 'Bookings', 'Salon', 'Team', 'Business']);
    expect(groups.flatMap((g) => g.items.map((i) => i.slug))).toEqual(['dashboard', 'appointments', 'calendar', 'stylist-calendar', 'salon', 'branches', 'categories', 'services', 'stylists', 'working-hours', 'stylist-day-off', 'holidays', 'customers', 'subscriptions']);
  });

  it('shows only what the session may read, and no empty group', () => {
    expect(ownerNav(['tenant_admin.services.read'])).toEqual([{label: 'Salon', items: [{href: '/partner/services', label: 'Services', slug: 'services'}]}]);
  });
});

describe('the owner layout', () => {
  it('draws the menu for a signed-in owner', async () => {
    await open({role: 'TENANT_ADMIN', permissions: all, display_name: 'Asha'});
    expect(screen.getByRole('navigation', {name: 'Main'})).toBeInTheDocument();
    expect(screen.getByText('Salon owner')).toBeInTheDocument();
    expect(screen.getByText('Screen')).toBeInTheDocument();
  });

  it.each([
    ['nobody', null],
    ['a stylist', {role: 'STYLIST', permissions: []}],
    ['an owner who must change the password', {role: 'TENANT_ADMIN', permissions: all, must_change_password: true}],
  ])('draws only the page for %s', async (_who, session) => {
    await open(session);
    expect(screen.queryByRole('navigation', {name: 'Main'})).not.toBeInTheDocument();
    expect(screen.getByText('Screen')).toBeInTheDocument();
  });
});
