import {render, screen} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import BookPage from './[id]/page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
  redirect: (path: string) => {
    throw new Error(`REDIRECT ${path}`);
  },
  useRouter: () => ({refresh: vi.fn()}),
}));

const open = (searchParams: {reschedule?: string} = {}) =>
  BookPage({params: Promise.resolve({id: 'salon-1'}), searchParams: Promise.resolve(searchParams)});

describe('the booking page while salon data cannot be read', () => {
  beforeEach(() => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    vi.stubEnv('MARKETPLACE_DEMO', 'false');
    jar.get.mockReturnValue({value: 'test-token'});
    stubBackend({SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}}, API_MARKETPLACE_PATH: {body: {}, status: 503}});
  });

  it('shows the same alert, header and Try again as the other public pages', async () => {
    render(await open());
    expect(screen.getByRole('heading', {level: 1, name: 'Salons are not available right now'})).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Salon data is temporarily unavailable.');
    expect(screen.getByRole('link', {name: 'Try again'})).toHaveAttribute('href', '/book/salon-1');
    expect(screen.getByRole('link', {name: 'Discover'})).toHaveAttribute('href', '/discover');
  });

  it('keeps the appointment being rescheduled in the address to retry', async () => {
    render(await open({reschedule: 'appt-1'}));
    expect(screen.getByRole('link', {name: 'Try again'})).toHaveAttribute('href', '/book/salon-1?reschedule=appt-1');
  });
});
