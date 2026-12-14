import {render, screen} from '@testing-library/react';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Discover from '../../app/discover/page';
import SalonPage from '../../app/salons/[id]/page';

const salon = {
  id: 'salon-1',
  name: 'Test Salon',
  city: 'Chennai',
  area: 'Adyar',
  description: 'Fixture salon.',
  rating: 4.5,
  services: [{id: 'cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
  stylists: [],
};

describe('public pages with one bad record', () => {
  beforeEach(() => {
    vi.stubEnv('MARKETPLACE_DEMO', 'false');
    vi.stubEnv('BOOKING_ENABLED', 'true');
    stubBackend({API_MARKETPLACE_PATH: {body: [{...salon, id: 'salon-2', name: 'Broken Salon', rating: 9}, salon]}});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
  });
  afterEach(() => vi.restoreAllMocks());

  it('lists the valid salon on discover', async () => {
    render(await Discover({searchParams: Promise.resolve({})}));
    expect(screen.getByText('1 results')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'View salon'})).toHaveAttribute('href', '/salons/salon-1');
    expect(screen.queryByText('Broken Salon')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keeps the valid salon bookable', async () => {
    render(await SalonPage({params: Promise.resolve({id: 'salon-1'})}));
    expect(screen.getByRole('link', {name: 'Book appointment'})).toHaveAttribute('href', '/book/salon-1');
  });
});
