import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Appointments from './appointments/page';
import Layout from './layout';
import Dashboard from './page';
import Profile from './profile/page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
  redirect: vi.fn(),
  useRouter: () => ({refresh: vi.fn()}),
}));

const backendAs = (role: string) =>
  stubBackend({
    SESSION_ENDPOINT: {body: {role}},
    BOOKING_LIST_PATH: {body: []},
    CUSTOMER_PROFILE_PATH: {body: {name: 'Test Customer', email: 'customer@example.com', phone: ''}},
  });

const segments = [
  ['dashboard', async () => Dashboard()],
  ['appointments', async () => Appointments()],
  ['profile', async () => Profile()],
  ['layout', async () => Layout({children: null})],
] as const;

describe.each(segments)('account %s authorizes itself', (_name, render) => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  it('refuses a visitor without calling the backend', async () => {
    const fetchMock = backendAs('CUSTOMER');
    jar.get.mockReturnValue(undefined);
    await expect(render()).rejects.toThrow('NOT_FOUND');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each(['TENANT_ADMIN', 'STYLIST', 'SUPER_ADMIN'])('refuses %s', async (role) => {
    const fetchMock = backendAs(role);
    await expect(render()).rejects.toThrow('NOT_FOUND');
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('renders for a customer', async () => {
    backendAs('CUSTOMER');
    await expect(render()).resolves.toBeTruthy();
  });
});
