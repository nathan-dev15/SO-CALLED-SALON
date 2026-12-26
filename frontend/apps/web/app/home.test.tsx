import {render, screen, within} from '@testing-library/react';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {supportEmail} from '../features/marketing/contact';
import Home from './page';

vi.mock('next/navigation', () => ({useRouter: () => ({refresh: vi.fn()})}));
vi.mock('next/headers', () => ({cookies: async () => ({get: () => undefined}), headers: async () => new Headers()}));
vi.mock('../lib/actions', () => ({signIn: vi.fn()}));

beforeEach(() => {
  vi.stubEnv('MARKETPLACE_DEMO', 'false');
  stubBackend({API_MARKETPLACE_PATH: {body: []}});
});
afterEach(() => vi.unstubAllEnvs());

describe.each([
  ['booking off', undefined],
  ['booking on', 'true'],
])('home page, %s', (_name, flag) => {
  beforeEach(() => vi.stubEnv('BOOKING_ENABLED', flag));

  it('has one h1 and one search button', async () => {
    render(await Home());
    expect(screen.getAllByRole('heading', {level: 1})).toHaveLength(1);
    expect(screen.getAllByRole('button', {name: 'Find salons'})).toHaveLength(1);
  });

  it('sends each city to its salons, and owners to the business portal', async () => {
    render(await Home());
    for (const city of ['Chennai', 'Coimbatore', 'Trichy']) {
      expect(screen.getByRole('link', {name: new RegExp(`Browse ${city} salons`)})).toHaveAttribute('href', `/discover?city=${city}`);
    }
    expect(screen.getByRole('link', {name: 'Business portal'})).toHaveAttribute('href', '/partner/login');
  });

  it('does not offer to register a salon, because salons join by invitation', async () => {
    render(await Home());
    expect(screen.queryByText(/register your salon/i)).not.toBeInTheDocument();
    expect(screen.getByText(/join by invitation/i)).toBeInTheDocument();
  });

  it('sends salon owners and stylists to their own sign-in page', async () => {
    render(await Home());
    expect(screen.getByRole('heading', {level: 2, name: 'Which one are you?'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Salon owner sign in'})).toHaveAttribute('href', '/partner/login');
    expect(screen.getByRole('link', {name: 'Stylist sign in'})).toHaveAttribute('href', '/stylist/login');
  });

  it('uses no inline style attribute, which the Content-Security-Policy forbids', async () => {
    const {container} = render(await Home());
    expect(container.querySelector('[style]')).toBeNull();
  });
});

describe('Super Admin home settings', () => {
  const settings = (over: object, theme: object = {}) => ({
    API_MARKETPLACE_PATH: {body: []},
    API_HOME_CONFIG_PATH: {body: {snow_enabled: true, theme: {accent: '#d9f76e', hero_style: 'light', ...theme}, promo_banner_url: null, ...over}},
  });

  it('shows snow and no banner when the settings cannot be read', async () => {
    const {container} = render(await Home());
    expect(container.querySelector('#owners canvas')).not.toBeNull();
    expect(screen.queryByRole('img', {name: 'Promotion'})).toBeNull();
  });

  it('removes the snow when it is switched off', async () => {
    stubBackend(settings({snow_enabled: false}));
    const {container} = render(await Home());
    expect(container.querySelector('#owners canvas')).toBeNull();
  });

  it('shows the banner from our own origin, with no inline style', async () => {
    stubBackend(settings({promo_banner_url: 'http://files.test/SCPRO/banner.png'}, {hero_style: 'dark'}));
    const {container} = render(await Home());
    expect(screen.getByRole('img', {name: 'Promotion'})).toHaveAttribute('src', '/home-banner');
    expect(screen.getByRole('heading', {level: 1}).closest('.bg-\\[\\#20231f\\]')).not.toBeNull();
    expect(container.querySelector('[style]')).toBeNull();
  });
});

describe('support address', () => {
  it('is shown as a mail link when SUPPORT_EMAIL is set', async () => {
    vi.stubEnv('SUPPORT_EMAIL', 'help@example.com');
    render(await Home());
    expect(screen.getByRole('link', {name: 'help@example.com'})).toHaveAttribute('href', 'mailto:help@example.com');
  });

  it('is left out when SUPPORT_EMAIL is not set', async () => {
    vi.stubEnv('SUPPORT_EMAIL', '');
    render(await Home());
    expect(screen.queryByRole('link', {name: /@/})).not.toBeInTheDocument();
  });

  it.each(['', '   ', 'not an address', 'a@b', 'x@y.z, other@y.z', 'javascript:alert(1)', '"><a@b.c'])('ignores %o', (value) => {
    vi.stubEnv('SUPPORT_EMAIL', value);
    expect(supportEmail()).toBeUndefined();
  });

  it('trims a good address', () => {
    vi.stubEnv('SUPPORT_EMAIL', ' help@example.com ');
    expect(supportEmail()).toBe('help@example.com');
  });
});

describe('the customer sign-in card', () => {
  it('is shown only when booking is on, because /login is not served while it is off', async () => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    const {unmount} = render(await Home());
    expect(screen.getByRole('heading', {level: 3, name: 'I book appointments'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Customer sign in'})).toHaveAttribute('href', '/login');
    expect(screen.getByRole('link', {name: 'Create an account'})).toHaveAttribute('href', '/register');
    unmount();
    vi.stubEnv('BOOKING_ENABLED', 'false');
    const off = render(await Home());
    expect(within(off.container).queryByRole('link', {name: 'Customer sign in'})).not.toBeInTheDocument();
    expect(within(off.container).queryByRole('link', {name: 'Create an account'})).not.toBeInTheDocument();
    expect(within(off.container).getByText('Customer accounts open together with online booking, soon.')).toBeInTheDocument();
    expect(within(off.container).getByRole('link', {name: 'Stylist sign in'})).toBeInTheDocument();
  });
});

describe('booking sections', () => {
  it('shows the booking steps and the cancel answer only when booking is on', async () => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    const {unmount} = render(await Home());
    expect(screen.getByText('3 · Book')).toBeInTheDocument();
    expect(screen.getByText('How do I cancel or reschedule?')).toBeInTheDocument();
    unmount();
    vi.stubEnv('BOOKING_ENABLED', 'false');
    const off = render(await Home());
    expect(within(off.container).queryByText('3 · Book')).not.toBeInTheDocument();
    expect(within(off.container).getByText('Online booking opens soon.')).toBeInTheDocument();
  });
});

describe('salons strip', () => {
  const salon = (id: string, name: string, city: string, prices: number[] = [500]) => ({
    id,
    name,
    city,
    area: 'Adyar',
    description: '',
    rating: null,
    services: prices.map((price, i) => ({id: `${id}-${i}`, name: 'Haircut', category: 'Hair', price, minutes: 30})),
    stylists: [],
  });
  const stripLinks = (container: HTMLElement) => [...container.querySelectorAll('#salons a[href^="/salons/"]')].map((a) => a.getAttribute('href'));

  it.each([
    ['booking off', undefined],
    ['booking on', 'true'],
  ])('lists salons from each city, each linking to its page, %s', async (_name, flag) => {
    vi.stubEnv('BOOKING_ENABLED', flag);
    stubBackend({
      API_MARKETPLACE_PATH: {body: [salon('c1', 'Alpha', 'Chennai', [900, 300]), salon('c2', 'Beta', 'Chennai'), salon('b1', 'Gamma', 'Coimbatore'), salon('t1', 'Delta', 'Trichy', [])]},
    });
    const {container} = render(await Home());
    expect(screen.getByRole('heading', {level: 2, name: 'Salons you can find today'})).toBeInTheDocument();
    expect(stripLinks(container)).toEqual(['/salons/c1', '/salons/b1', '/salons/t1', '/salons/c2']);
    expect(screen.getByRole('heading', {level: 3, name: 'Alpha'})).toBeInTheDocument();
    expect(screen.getByText(/^From .*300/)).toBeInTheDocument();
    expect(screen.getByText('Services not listed yet')).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('is left out when no salon is listed', async () => {
    const {container} = render(await Home());
    expect(container.querySelector('#salons')).toBeNull();
    expect(screen.queryByText('Salons you can find today')).not.toBeInTheDocument();
  });

  it('is left out, and the page still opens, when salon data cannot be read', async () => {
    stubBackend({API_MARKETPLACE_PATH: {body: {}, status: 503}});
    const {container} = render(await Home());
    expect(container.querySelector('#salons')).toBeNull();
    expect(screen.getByRole('heading', {level: 1})).toBeInTheDocument();
  });

  it('makes no claim that the salons are new', async () => {
    stubBackend({API_MARKETPLACE_PATH: {body: [salon('c1', 'Alpha', 'Chennai')]}});
    render(await Home());
    expect(screen.queryByText(/\bnew\b/i)).not.toBeInTheDocument();
  });
});

describe('home page accent', () => {
  it('asks for the sheet of the chosen colour, so an open tab picks up a change', async () => {
    stubBackend({API_MARKETPLACE_PATH: {body: []}, API_HOME_CONFIG_PATH: {body: {snow_enabled: false, theme: {accent: '#ff8800', hero_style: 'light'}, promo_banner_url: null}}});
    render(await Home());
    expect(screen.getByRole('main')).toHaveAttribute('data-accent', '#ff8800');
    expect(document.querySelector('link[href="/home-theme.css?accent=%23ff8800"]')).not.toBeNull();
  });
});

describe('home page dark hero', () => {
  afterEach(() => vi.unstubAllEnvs());
  it.each([['dark', true], ['light', false]])('gives the middle booking card its own edge only on a %s hero', async (hero_style, edged) => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    stubBackend({API_MARKETPLACE_PATH: {body: []}, API_HOME_CONFIG_PATH: {body: {snow_enabled: false, theme: {accent: '#d9f76e', hero_style}, promo_banner_url: null}}});
    const {container} = render(await Home());
    expect(container.querySelector('[data-card=hold]')!.classList.contains('border')).toBe(edged);
  });
});
