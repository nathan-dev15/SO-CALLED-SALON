import {render} from '@testing-library/react';
import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import type {ReactNode} from 'react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import Discover from './discover/page';
import ForSalons from './for-salons/page';
import ErrorPage from './error';
import InvitationPage from './invitation/accept/page';
import LoginPage, {generateMetadata as loginTitle} from './login/page';
import SignOutUnconfirmed from './login/sign-out-unconfirmed/page';
import NotFound from './not-found';
import Home from './page';
import PartnerLogin from './partner/login/page';
import ForgotPage from './password/forgot/page';
import ResetPage from './password/reset/page';
import RegisterPage, {generateMetadata as registerTitle} from './register/page';
import SalonPage from './salons/[id]/page';
import StylistLogin from './stylist/login/page';
import StylistPage from './stylists/[id]/page';
import VerifyEmailPage, {generateMetadata as verifyEmailTitle} from './verify-email/page';
import ResendPage, {generateMetadata as resendTitle} from './verify-email/resend/page';

// The forms call server actions, which have their own tests.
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
vi.mock('../lib/actions', () => ({signIn: vi.fn()}));
vi.mock('../lib/account-actions', () => ({requestPasswordReset: vi.fn(), setNewPassword: vi.fn(), verifyEmail: vi.fn(), resendVerification: vi.fn()}));
vi.mock('../features/booking/actions', () => ({updateProfile: vi.fn(), registerCustomer: vi.fn()}));

/** The addresses the app serves, read from the page files, so that a link to a page that does not exist is caught. */
function pageRoutes(dir: string, prefix = ''): string[] {
  return readdirSync(dir, {withFileTypes: true}).flatMap((entry) =>
    entry.isDirectory() ? pageRoutes(join(dir, entry.name), `${prefix}/${entry.name}`) : entry.name === 'page.tsx' ? [prefix || '/'] : [],
  );
}
const served = pageRoutes(import.meta.dirname).map((route) => new RegExp(`^${route.replace(/\[[^/\]]+\]/g, '[^/]+')}$`));
const exists = (path: string) => served.some((route) => route.test(path));

/** Pages that exist only while customer booking is on. */
const hidden = [/^\/login$/, /^\/register$/, /^\/book(\/|$)/, /^\/verify-email(\/|$)/];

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

const salonData = () => stubBackend({API_MARKETPLACE_PATH: {body: [salon]}});
const salonDown = () => stubBackend({API_MARKETPLACE_PATH: {body: {}, status: 503}});

type Page = [name: string, open: () => ReactNode | Promise<ReactNode>, prepare?: () => void];
const always: Page[] = [
  ['home', () => <Home />],
  ['for salons', () => <ForSalons />],
  ['discover', () => Discover({searchParams: Promise.resolve({})}), salonData],
  ['discover, salon data unavailable', () => Discover({searchParams: Promise.resolve({})}), salonDown],
  ['salon', () => SalonPage({params: Promise.resolve({id: 'salon-1'})}), salonData],
  ['salon, salon data unavailable', () => SalonPage({params: Promise.resolve({id: 'salon-1'})}), salonDown],
  ['stylist', () => StylistPage({params: Promise.resolve({id: 'sty-1'}), searchParams: Promise.resolve({})}), salonData],
  ['page not found', () => <NotFound />],
  ['unexpected error', () => <ErrorPage error={new Error('boom')} retry={vi.fn()} />],
  ['owner sign-in', () => <PartnerLogin />],
  ['stylist sign-in', () => <StylistLogin />],
  ['forgot password', () => <ForgotPage />],
  ['reset password', () => <ResetPage />],
  ['accept invitation', () => <InvitationPage />],
  ['sign-out not confirmed', () => <SignOutUnconfirmed />],
];
const bookingOnly: Page[] = [
  ['customer sign-in', () => <LoginPage />],
  ['register', () => <RegisterPage />],
  ['verify email', () => <VerifyEmailPage />],
  ['resend verification', () => <ResendPage />],
];

const linksOf = (container: HTMLElement) =>
  [...container.querySelectorAll('a[href]')]
    .map((anchor) => anchor.getAttribute('href') ?? '')
    .filter((href) => href.startsWith('/'))
    .map((href) => href.split(/[?#]/)[0]!);

describe('the route list this test relies on', () => {
  it('is read from the page files, so it cannot pass by being empty', () => {
    expect(exists('/')).toBe(true);
    expect(exists('/discover')).toBe(true);
    expect(exists('/salons/some-salon')).toBe(true);
    expect(exists('/book/some-salon')).toBe(true);
    expect(exists('/partner/login')).toBe(true);
    expect(exists('/no-such-page')).toBe(false);
    expect(exists('/salons')).toBe(false);
  });
});

describe.each([
  ['off', undefined],
  ['on', 'true'],
])('links on the public pages with customer booking %s', (state, flag) => {
  beforeEach(() => {
    vi.stubEnv('BOOKING_ENABLED', flag);
    vi.stubEnv('MARKETPLACE_DEMO', 'false');
  });

  it.each(always)('%s links only to pages that exist', async (_name, open, prepare) => {
    prepare?.();
    const {container} = render(<>{await open()}</>);
    const links = linksOf(container);
    expect(links.length).toBeGreaterThan(0);
    for (const link of links) expect(exists(link), link).toBe(true);
    if (state === 'off') for (const link of links) expect(hidden.some((page) => page.test(link)), `${link} is hidden while booking is off`).toBe(false);
  });

  it.each(always)('%s has one main landmark and one top-level heading', async (_name, open, prepare) => {
    prepare?.();
    const {container} = render(<>{await open()}</>);
    expect(container.querySelectorAll('main')).toHaveLength(1);
    expect(container.querySelectorAll('h1')).toHaveLength(1);
  });

  if (flag) {
    it.each(bookingOnly)('%s links only to pages that exist', async (_name, open) => {
      const {container} = render(<>{await open()}</>);
      for (const link of linksOf(container)) expect(exists(link), link).toBe(true);
    });

    it.each(bookingOnly)('%s has one main landmark and one top-level heading', async (_name, open) => {
      const {container} = render(<>{await open()}</>);
      expect(container.querySelectorAll('main')).toHaveLength(1);
      expect(container.querySelectorAll('h1')).toHaveLength(1);
    });
  } else {
    it.each([
      ['customer sign-in', () => LoginPage()],
      ['register', () => RegisterPage()],
      ['verify email', () => VerifyEmailPage()],
      ['resend verification', () => ResendPage()],
    ])('%s is not found', (_name, open) => {
      expect(open).toThrow('NOT_FOUND');
    });
  }
});

// Next.js sends a page's metadata even when the page answers 404, so a hidden page that names itself gives itself away.
describe('the title of a page that exists only while customer booking is on', () => {
  const titles = [
    ['customer sign-in', loginTitle],
    ['register', registerTitle],
    ['verify email', verifyEmailTitle],
    ['resend verification', resendTitle],
  ] as const;

  it.each(titles)('%s names itself only while booking is on', (_name, titleOf) => {
    vi.stubEnv('BOOKING_ENABLED', undefined);
    expect(titleOf()).not.toHaveProperty('title');
    vi.stubEnv('BOOKING_ENABLED', 'true');
    expect(titleOf()).toHaveProperty('title');
  });

  it.each([
    ['verify email', verifyEmailTitle],
    ['resend verification', resendTitle],
  ] as const)('%s stays out of search results either way', (_name, titleOf) => {
    vi.stubEnv('BOOKING_ENABLED', undefined);
    expect(titleOf()).toMatchObject({robots: {index: false, follow: false}});
    vi.stubEnv('BOOKING_ENABLED', 'true');
    expect(titleOf()).toMatchObject({robots: {index: false, follow: false}});
  });
});
