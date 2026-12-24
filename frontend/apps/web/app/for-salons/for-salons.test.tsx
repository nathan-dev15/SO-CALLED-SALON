import {render, screen} from '@testing-library/react';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import ForSalons, {metadata} from './page';

vi.mock('next/navigation', () => ({useRouter: () => ({refresh: vi.fn()})}));
vi.mock('next/headers', () => ({cookies: async () => ({get: () => undefined}), headers: async () => new Headers()}));

afterEach(() => vi.unstubAllEnvs());

describe.each([
  ['booking off', undefined],
  ['booking on', 'true'],
])('for-salons page, %s', (_name, flag) => {
  beforeEach(() => vi.stubEnv('BOOKING_ENABLED', flag));

  it('has one h1, a business portal link, and no way to register a salon', () => {
    const {container} = render(<ForSalons />);
    expect(screen.getAllByRole('heading', {level: 1})).toHaveLength(1);
    expect(screen.getAllByRole('link', {name: /business portal/i}).length).toBeGreaterThan(0);
    expect(container.querySelector('a[href="/register"]')).toBeNull();
    expect(screen.queryByText(/register your salon/i)).not.toBeInTheDocument();
    expect(screen.getByText(/join by invitation/i)).toBeInTheDocument();
  });

  it('uses no inline style attribute, which the Content-Security-Policy forbids', () => {
    expect(render(<ForSalons />).container.querySelector('[style]')).toBeNull();
  });
});

it('says nothing about booking while booking is off', () => {
  vi.stubEnv('BOOKING_ENABLED', undefined);
  const {container} = render(<ForSalons />);
  expect(screen.queryByText(/Book/)).not.toBeInTheDocument();
  expect(container.querySelector('a[href^="/book"], a[href="/login"], a[href="/register"]')).toBeNull();
  expect(screen.getByText(/Online booking opens soon/)).toBeInTheDocument();
});

it('describes online booking when it is on', () => {
  vi.stubEnv('BOOKING_ENABLED', 'true');
  render(<ForSalons />);
  expect(screen.getByText(/held for two minutes/)).toBeInTheDocument();
});

it('shows the support address only when it is set', () => {
  vi.stubEnv('SUPPORT_EMAIL', 'help@example.com');
  const {unmount} = render(<ForSalons />);
  expect(screen.getAllByRole('link', {name: /help@example.com|write to us/i}).length).toBeGreaterThan(0);
  unmount();
  vi.stubEnv('SUPPORT_EMAIL', '');
  const {container} = render(<ForSalons />);
  expect(container.querySelector('a[href^="mailto:"]')).toBeNull();
});

it('names itself and describes itself for search', () => {
  expect(metadata.title).toBe('For salon owners');
  expect(String(metadata.description)).toMatch(/Chennai, Coimbatore or Trichy/);
});
