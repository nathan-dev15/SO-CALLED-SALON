import {render, screen, within} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {ReportsScreen} from './screen';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({
  usePathname: () => '/dashboard/reports',
  useRouter: () => ({push: vi.fn(), replace: vi.fn()}),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

// 30 days, one booking each.
const rows = Array.from({length: 30}, (_, i) => {
  const period = `2026-11-${String(30 - i).padStart(2, '0')}`;
  return {id: period, values: {period, revenue: '100.00', bookings: 1, new_salons: 0}};
});

async function open(query: Record<string, string>) {
  stubBackend({
    SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.reports.read']}},
    SUPER_ADMIN_REPORTS_PATH: {body: {rows}},
  });
  render(await ReportsScreen({query}));
}
const pages = () => within(screen.getByRole('navigation', {name: 'Pages'}));

beforeEach(() => jar.get.mockReturnValue({value: 'token'}));

describe('reports screen paging', () => {
  it('shows ten days at a time while the totals cover all of them', async () => {
    await open({});
    expect(pages().getByText('Showing 1–10 of 30')).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(11);
    expect(screen.getByText('Bookings', {selector: 'span'}).parentElement).toHaveTextContent('30');
  });

  it('keeps the chart choices in the page links and stops at the last page', async () => {
    await open({span: 'month', page: '99'});
    expect(pages().getByText('Showing 21–30 of 30')).toBeInTheDocument();
    expect(pages().getByRole('link', {name: 'Page 2'}).getAttribute('href')).toContain('span=month');
  });
});
