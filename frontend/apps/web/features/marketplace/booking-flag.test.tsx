import {render, screen} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import BookPage from '../../app/book/[id]/page';
import LoginPage from '../../app/login/page';
import Home from '../../app/page';
import PartnerLogin from '../../app/partner/login/page';
import RegisterPage from '../../app/register/page';
import SalonPage from '../../app/salons/[id]/page';
import StylistLogin from '../../app/stylist/login/page';
import StylistPage from '../../app/stylists/[id]/page';
import {Header} from './components';
import {bookingEnabled} from './flags';

vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
  redirect: (path: string) => {
    throw new Error(`REDIRECT ${path}`);
  },
  useRouter: () => ({refresh: vi.fn()}),
}));
vi.mock('next/headers', () => ({cookies: async () => ({get: () => undefined}), headers: async () => new Headers()}));
// The forms call server actions, which have their own tests.
vi.mock('../../lib/actions', () => ({signIn: vi.fn()}));
vi.mock('../booking/actions', () => ({updateProfile: vi.fn(), registerCustomer: vi.fn()}));

const salon = {
  id: 'salon-1',
  name: 'Test Salon',
  city: 'Chennai',
  area: 'Adyar',
  description: 'Fixture salon.',
  rating: null,
  services: [{id: 'cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
  stylists: [{id: 'sty-1', name: 'Test Stylist', specialty: '', bio: ''}],
};

const salonPage = async () => render(await SalonPage({params: Promise.resolve({id: 'salon-1'})}));
const stylistPage = async () => render(await StylistPage({params: Promise.resolve({id: 'sty-1'}), searchParams: Promise.resolve({})}));
const bookPage = () => BookPage({params: Promise.resolve({id: 'salon-1'}), searchParams: Promise.resolve({})});
const link = (name: string | RegExp) => screen.queryByRole('link', {name});

beforeEach(() => {
  vi.stubEnv('MARKETPLACE_DEMO', 'false');
  stubBackend({API_MARKETPLACE_PATH: {body: [salon]}});
});

it.each([undefined, '', 'false', 'TRUE', '1'])('is off when BOOKING_ENABLED is %o', (value) => {
  vi.stubEnv('BOOKING_ENABLED', value);
  expect(bookingEnabled()).toBe(false);
});

describe('with booking off', () => {
  beforeEach(() => {
    vi.stubEnv('BOOKING_ENABLED', undefined);
  });

  it('keeps business sign-in but no customer sign-in in the header', () => {
    render(<Header />);
    expect(link('Sign in')).not.toBeInTheDocument();
    expect(link('For business')).toHaveAttribute('href', '/partner/login');
  });

  it('does not invite booking on the home page', async () => {
    render(await Home());
    expect(screen.getByRole('heading', {level: 1})).toHaveTextContent(/^Find your salon\.$/);
    expect(screen.queryByText(/Book/)).not.toBeInTheDocument();
    expect(document.querySelector('a[href^="/book"], a[href="/register"], a[href="/login"]')).toBeNull();
  });

  it('has no booking link on the salon page, and says booking is not open', async () => {
    const {container} = await salonPage();
    expect(link('Book appointment')).not.toBeInTheDocument();
    expect(container.querySelector('a[href^="/book"], a[href="/register"], a[href="/login"]')).toBeNull();
    expect(screen.getByText('Online booking is not open yet.')).toBeInTheDocument();
  });

  it('offers sharing the salon on WhatsApp', async () => {
    await salonPage();
    const href = link(/Share on WhatsApp/)?.getAttribute('href') ?? '';
    expect(href).toMatch(/^https:\/\/wa\.me\/\?text=/);
    expect(new URL(href).searchParams.get('text')).toContain('Test Salon, Adyar, Chennai on SO-CALLED SALON');
  });

  it('has no booking sentence on the stylist page', async () => {
    await stylistPage();
    expect(screen.queryByText(/booking/i)).not.toBeInTheDocument();
  });

  it.each([
    ['/login', () => LoginPage()],
    ['/register', () => RegisterPage()],
  ])('serves no %s page', (_path, open) => {
    expect(open).toThrow('NOT_FOUND');
  });

  it('serves no /book page, and does not send the visitor to sign-in', async () => {
    await expect(bookPage()).rejects.toThrow('NOT_FOUND');
  });

  it.each([
    ['owner', PartnerLogin, 'Log in'],
    ['stylist', StylistLogin, 'Sign in'],
  ])('keeps the %s sign-in page', (_role, Page, button) => {
    render(<Page />);
    expect(screen.getByRole('button', {name: button})).toBeInTheDocument();
  });
});

describe('with booking on', () => {
  beforeEach(() => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
  });

  it('shows customer sign-in in the header', () => {
    render(<Header />);
    expect(link('Sign in')).toHaveAttribute('href', '/login');
  });

  it('invites booking on the home page', async () => {
    render(await Home());
    expect(screen.getByRole('heading', {level: 1})).toHaveTextContent(/^Find your salon\.\s*Book your time\.$/);
  });

  it('offers sharing the salon on WhatsApp', async () => {
    await salonPage();
    const href = link(/Share on WhatsApp/)?.getAttribute('href') ?? '';
    expect(href).toMatch(/^https:\/\/wa\.me\/\?text=/);
    expect(new URL(href).searchParams.get('text')).toContain('Test Salon, Adyar, Chennai on SO-CALLED SALON');
  });

  it('links to booking from the salon page', async () => {
    await salonPage();
    expect(link('Book appointment')).toHaveAttribute('href', '/book/salon-1');
    expect(screen.getByText('Live availability is checked during booking.')).toBeInTheDocument();
  });

  it('leaves no unfinished-feature sentence on the stylist page', async () => {
    const {container} = await stylistPage();
    expect(screen.getByRole('heading', {level: 1, name: 'Test Stylist'})).toBeInTheDocument();
    expect(container).not.toHaveTextContent(/will be connected|booking phase/i);
  });

  it('serves customer sign-in with a link to sign-up', () => {
    render(<LoginPage />);
    expect(screen.getByRole('heading', {name: 'Customer sign in'})).toBeInTheDocument();
    expect(link('Create account')).toHaveAttribute('href', '/register');
  });

  it('serves the sign-up page', () => {
    render(<RegisterPage />);
    expect(screen.getByRole('heading', {name: 'Create customer account'})).toBeInTheDocument();
  });

  it('sends a visitor of /book to customer sign-in', async () => {
    await expect(bookPage()).rejects.toThrow('REDIRECT /login');
  });
});
