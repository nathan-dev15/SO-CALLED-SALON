import {render, screen} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Appointments from './appointments/page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
  useRouter: () => ({refresh: vi.fn()}),
}));

/** What the backend sends: `total` is a Decimal, so a JSON string; `start` is an instant. */
const booked = {
  id: '0f8fad5b-d9cb-469f-a165-70867728950e',
  salon_id: 'salon-1',
  salon_name: 'Test Salon',
  start: '2026-12-25T04:30:00Z',
  status: 'confirmed',
  total: '1250.50',
  can_cancel: false,
  can_reschedule: false,
  stylist_name: 'Asha',
  services: ['Haircut'],
};

const list = async (...appointments: object[]) => {
  stubBackend({SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}}, BOOKING_LIST_PATH: {body: appointments}});
  render(await Appointments());
};

describe('the customer appointment list', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  it('writes the price like every other price', async () => {
    await list(booked);
    expect(screen.getByText(/₹1,250\.50/)).toBeInTheDocument();
  });

  it('gives the time in India time, without seconds, and the status as words', async () => {
    await list(booked, {...booked, id: 'second-appointment', status: 'no_show'});
    expect(screen.getByText('25 Dec 2026, 10:00 am IST · Confirmed · ₹1,250.50')).toBeInTheDocument();
    expect(screen.getByText('25 Dec 2026, 10:00 am IST · No-show · ₹1,250.50')).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/10:00:00|no_show/);
  });
});
