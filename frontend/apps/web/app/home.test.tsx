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

  it('has one h1 and one search button', () => {
    render(<Home />);
    expect(screen.getAllByRole('heading', {level: 1})).toHaveLength(1);
    expect(screen.getAllByRole('button', {name: 'Find salons'})).toHaveLength(1);
  });

  it('sends each city to its salons, and owners to the business portal', () => {
    render(<Home />);
    for (const city of ['Chennai', 'Coimbatore', 'Trichy']) {
      expect(screen.getByRole('link', {name: new RegExp(`Browse ${city} salons`)})).toHaveAttribute('href', `/discover?city=${city}`);
    }
    expect(screen.getByRole('link', {name: 'Business portal'})).toHaveAttribute('href', '/partner/login');
  });

  it('does not offer to register a salon, because salons join by invitation', () => {
    render(<Home />);
    expect(screen.queryByText(/register your salon/i)).not.toBeInTheDocument();
    expect(screen.getByText(/join by invitation/i)).toBeInTheDocument();
  });

  it('uses no inline style attribute, which the Content-Security-Policy forbids', () => {
    const {container} = render(<Home />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});

describe('support address', () => {
  it('is shown as a mail link when SUPPORT_EMAIL is set', () => {
    vi.stubEnv('SUPPORT_EMAIL', 'help@example.com');
    render(<Home />);
    expect(screen.getByRole('link', {name: 'help@example.com'})).toHaveAttribute('href', 'mailto:help@example.com');
  });

  it('is left out when SUPPORT_EMAIL is not set', () => {
    vi.stubEnv('SUPPORT_EMAIL', '');
    render(<Home />);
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

describe('booking sections', () => {
  it('shows the booking steps and the cancel answer only when booking is on', () => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    const {unmount} = render(<Home />);
    expect(screen.getByText('3 · Book')).toBeInTheDocument();
    expect(screen.getByText('How do I cancel or reschedule?')).toBeInTheDocument();
    unmount();
    vi.stubEnv('BOOKING_ENABLED', 'false');
    const off = render(<Home />);
    expect(within(off.container).queryByText('3 · Book')).not.toBeInTheDocument();
    expect(within(off.container).getByText('Online booking opens soon.')).toBeInTheDocument();
  });
});
