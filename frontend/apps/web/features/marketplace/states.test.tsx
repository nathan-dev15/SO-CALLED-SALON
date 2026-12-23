import {cleanup, render, screen} from '@testing-library/react';
import {afterEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Discover from '../../app/discover/page';
import NotFound from '../../app/not-found';
import Home from '../../app/page';
import SalonPage from '../../app/salons/[id]/page';
import StylistPage from '../../app/stylists/[id]/page';
import {formatLocation} from './model';

vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const stylist = {id: 'sty-1', name: 'Test Stylist', specialty: 'Hair styling', bio: 'Test profile.'};
const salon = {
  id: 'salon-1',
  name: 'Test Salon',
  city: 'Chennai',
  area: 'Adyar',
  description: 'Fixture salon.',
  rating: null as number | null,
  services: [{id: 'cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
  stylists: [stylist],
};

const serve = (body: unknown, status?: number) => {
  vi.stubEnv('MARKETPLACE_DEMO', 'false');
  stubBackend({API_MARKETPLACE_PATH: {body, status}});
};

const discover = async (params: Record<string, string> = {}) => render(await Discover({searchParams: Promise.resolve(params)}));
const salonPage = async (id = 'salon-1') => render(await SalonPage({params: Promise.resolve({id})}));
const stylistPage = async (salonId?: string, id = 'sty-1') =>
  render(await StylistPage({params: Promise.resolve({id}), searchParams: Promise.resolve(salonId === undefined ? {} : {salon: salonId})}));

afterEach(() => vi.restoreAllMocks());

describe('empty catalogue and no match', () => {
  it('says no salons are listed yet, without a count, when there are none', async () => {
    serve([]);
    await discover({sort: 'price'});
    expect(screen.getByText('No salons are listed yet.')).toBeInTheDocument();
    expect(screen.queryByText(/results/)).not.toBeInTheDocument();
    expect(screen.queryByRole('link', {name: 'Clear filters'})).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each([
    ['match nothing', [salon]],
    ['are used on an empty catalogue', []],
  ])('offers to clear the filters when they %s', async (_label, salons) => {
    serve(salons);
    await discover({city: 'Nowhere'});
    expect(screen.getByText('No matching salons. Try another city or service.')).toBeInTheDocument();
    expect(screen.getByText('0 results')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Clear filters'})).toHaveAttribute('href', '/discover');
  });
});

describe('salon cards', () => {
  it('put each salon name under a heading, so a screen reader can move from salon to salon', async () => {
    serve([salon, {...salon, id: 'salon-2', name: 'Second Salon'}]);
    await discover();
    expect(screen.getByRole('heading', {level: 1, name: 'Discover salons'})).toBeInTheDocument();
    expect(screen.getAllByRole('heading', {level: 2}).map((heading) => heading.textContent)).toEqual(['Test Salon', 'Second Salon']);
  });
});

describe('result count', () => {
  it.each([
    [1, '1 result'],
    [2, '2 results'],
  ])('is plural only when it has to be (%i salon)', async (count, text) => {
    serve(Array.from({length: count}, (_, index) => ({...salon, id: `salon-${index}`, name: `Salon ${index}`})));
    await discover();
    expect(screen.getByText(text)).toBeInTheDocument();
  });
});

describe('prices', () => {
  const priced = {
    ...salon,
    services: [
      {id: 'cut', name: 'Haircut', category: 'Hair', price: 1250, minutes: 30},
      {id: 'dye', name: 'Colour', category: 'Hair', price: 499.5, minutes: 60},
    ],
  };

  it('are written the same way on the salon card and the salon page', async () => {
    serve([priced]);
    await discover();
    expect(screen.getByText('From ₹499.50')).toBeInTheDocument();
    cleanup();
    await salonPage();
    expect(screen.getByText('₹1,250')).toBeInTheDocument();
    expect(screen.getByText('₹499.50')).toBeInTheDocument();
  });
});

describe('unavailable salon data', () => {
  it.each([
    ['discover', () => discover(), '/discover'],
    ['discover with filters', () => discover({city: 'Chennai', q: 'hair cut'}), '/discover?q=hair+cut&city=Chennai'],
    ['a salon', () => salonPage(), '/salons/salon-1'],
    ['a stylist', () => stylistPage('salon-1'), '/stylists/sty-1?salon=salon-1'],
    ['a stylist without a salon', () => stylistPage(), '/stylists/sty-1'],
  ])('shows only an alert with a heading and Try again on %s', async (_label, open, retry) => {
    serve({}, 429);
    await open();
    expect(screen.getByRole('alert')).toHaveTextContent('Salon data is temporarily unavailable.');
    expect(screen.getByRole('heading', {level: 1, name: 'Salons are not available right now'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Try again'})).toHaveAttribute('href', retry);
    expect(screen.queryByText(/results|No salons|No matching/)).not.toBeInTheDocument();
  });
});

describe('empty text', () => {
  const bare = {...salon, area: '', description: '  ', stylists: [{...stylist, specialty: '', bio: ''}]};

  it.each([
    [{area: 'Adyar', city: 'Chennai'}, 'Adyar, Chennai'],
    [{area: '', city: 'Chennai'}, 'Chennai'],
    [{area: '  ', city: 'Chennai'}, 'Chennai'],
  ])('formats the location %o', (location, text) => {
    expect(formatLocation(location)).toBe(text);
  });

  it('leaves no stray comma, separator or empty paragraph on the salon page', async () => {
    serve([bare]);
    const {container} = await salonPage();
    expect(screen.getByText('Chennai')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Test Stylist →'})).toBeInTheDocument();
    expect([...container.querySelectorAll('p')].filter((p) => !p.textContent?.trim())).toEqual([]);
  });

  it('leaves out an empty specialty and bio on the stylist page', async () => {
    serve([bare]);
    const {container} = await stylistPage('salon-1');
    expect([...container.querySelectorAll('p')].filter((p) => !p.textContent?.trim())).toEqual([]);
    expect(screen.queryByText('Hair styling')).not.toBeInTheDocument();
  });

  it('shows the text when there is some', async () => {
    serve([salon]);
    await stylistPage('salon-1');
    expect(screen.getByText('Hair styling')).toBeInTheDocument();
    expect(screen.getByText('Test profile.')).toBeInTheDocument();
  });
});

describe('a salon with no services or stylists listed yet', () => {
  const empty = {...salon, services: [], stylists: []};

  it('says there are no services and shows no empty stylists heading', async () => {
    serve([empty]);
    await salonPage();
    expect(screen.getByRole('heading', {name: 'Services and prices'})).toBeInTheDocument();
    expect(screen.getByText('No services are listed yet.')).toBeInTheDocument();
    expect(screen.queryByRole('heading', {name: 'Meet the stylists'})).not.toBeInTheDocument();
    expect(screen.getByText('Online booking is not open yet.')).toBeInTheDocument();
  });

  it('offers no booking, and promises no availability, even while booking is on', async () => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    serve([empty]);
    await salonPage();
    expect(screen.queryByRole('link', {name: 'Book appointment'})).not.toBeInTheDocument();
    expect(screen.queryByText(/availability is checked/)).not.toBeInTheDocument();
  });

  it('keeps both headings and the booking link for a salon that has them', async () => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    serve([salon]);
    await salonPage();
    expect(screen.getByRole('heading', {name: 'Meet the stylists'})).toBeInTheDocument();
    expect(screen.queryByText('No services are listed yet.')).not.toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Book appointment'})).toHaveAttribute('href', '/book/salon-1');
  });
});

describe('stylist address', () => {
  const second = {...salon, id: 'salon-2', name: 'Second Salon'};

  it('falls back to a salon that lists the stylist when ?salon= is missing', async () => {
    serve([{...salon, id: 'salon-0', stylists: []}, second]);
    await stylistPage();
    expect(screen.getByRole('link', {name: '← Second Salon'})).toHaveAttribute('href', '/salons/salon-2');
  });

  it('keeps the salon named in the address', async () => {
    serve([salon, second]);
    await stylistPage('salon-2');
    expect(screen.getByRole('link', {name: '← Second Salon'})).toBeInTheDocument();
  });

  it.each([
    ['the named salon does not list the stylist', 'other', 'sty-1'],
    ['no salon lists the stylist', undefined, 'sty-9'],
  ])('is not found when %s', async (_label, salonId, id) => {
    serve([salon]);
    await expect(stylistPage(salonId, id)).rejects.toThrow('NOT_FOUND');
  });

  it('is not found for an unknown salon', async () => {
    serve([salon]);
    await expect(salonPage('no-such-salon')).rejects.toThrow('NOT_FOUND');
  });
});

describe('ratings and location claims', () => {
  it('shows no rating text or rating sort while there are no ratings', async () => {
    serve([salon]);
    await discover();
    expect(screen.queryByText(/Not rated|\/ 5/)).not.toBeInTheDocument();
    expect(screen.queryByRole('option', {name: 'Rating'})).not.toBeInTheDocument();
    expect(screen.getByRole('option', {name: 'Lowest price'})).toBeInTheDocument();
  });

  it('does not claim the salons are near the visitor', () => {
    render(<Home />);
    expect(screen.queryByText(/near you/i)).not.toBeInTheDocument();
  });
});

describe('not-found page', () => {
  it('has the header and a link to discovery', () => {
    render(<NotFound />);
    expect(screen.getByRole('heading', {level: 1, name: 'Page not found'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Discover'})).toHaveAttribute('href', '/discover');
    expect(screen.getByRole('link', {name: 'Discover salons'})).toHaveAttribute('href', '/discover');
  });
});
