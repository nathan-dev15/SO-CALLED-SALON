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

describe('public salon contact details', () => {
  const renderSalon = async (details: {address?: unknown; phone?: unknown}) => {
    vi.stubEnv('MARKETPLACE_DEMO', 'false');
    stubBackend({API_MARKETPLACE_PATH: {body: [{...salon, ...details}]}});
    render(await SalonPage({params: Promise.resolve({id: salon.id})}));
  };

  it('shows the address and a callable phone number alongside the existing location', async () => {
    await renderSalon({address: '1 Main Road', phone: '+91 (44) 1234-5678'});
    expect(screen.getByText('Adyar, Chennai')).toBeInTheDocument();
    expect(screen.getByText('Address')).toBeInTheDocument();
    expect(screen.getByText('1 Main Road')).toBeInTheDocument();
    expect(screen.getByText('Phone')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: '+91 (44) 1234-5678'})).toHaveAttribute('href', 'tel:+914412345678');
  });

  it.each([{}, {address: ' ', phone: '\t'}, {address: null, phone: 12345}])('hides unavailable contact details (%j)', async details => {
    await renderSalon(details);
    expect(screen.getByRole('heading', {name: salon.name})).toBeInTheDocument();
    expect(screen.queryByText('Address')).not.toBeInTheDocument();
    expect(screen.queryByText('Phone')).not.toBeInTheDocument();
  });

  it('displays phone text with extension information without creating a dial link', async () => {
    await renderSalon({phone: '555-0100 ext. 2'});
    expect(screen.getByText('555-0100 ext. 2')).toBeInTheDocument();
    expect(screen.queryByRole('link', {name: '555-0100 ext. 2'})).not.toBeInTheDocument();
  });
});
