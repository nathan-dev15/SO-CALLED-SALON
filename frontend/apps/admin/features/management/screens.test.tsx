import {render, screen, within} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import {Screen} from './screens';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard'}));
vi.mock('./actions', () => ({mutate: vi.fn()}));

const render0 = (slug: string, rows: object[], extra: Partial<Parameters<typeof Screen>[0]> = {}) =>
  render(<Screen role="SUPER_ADMIN" slug={slug} data={{rows: rows as never, metrics: extra.data?.metrics}} canWrite={false} basePath={`/dashboard/${slug}`} query={extra.query ?? {}} fields={[]} exportHref={extra.exportHref} />);

const appt = (id: string, status: string, customer: string) => ({id, values: {starts_at: '2026-12-10T09:30:00Z', salon_name: 'Lime Studio', stylist_name: 'Mia', customer_name: customer, services: 'Haircut', total: '450.00', status}});

describe('generic screens', () => {
  it('appointments: offers date range and status chips, with a per-row status badge', () => {
    render0('appointments', [appt('a1', 'confirmed', 'Rob'), appt('a2', 'no_show', 'Sam')], {query: {status: 'confirmed'}});
    expect(screen.getByRole('group', {name: 'Filter by status'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'No show'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Confirmed'})).toHaveAttribute('aria-current', 'true');
    const robRow = within(screen.getByRole('row', {name: /Rob/}));
    expect(robRow.getByText('Confirmed')).toBeInTheDocument();
    expect(robRow.getByText('₹450')).toBeInTheDocument();
  });

  it('appointments: shows a named empty state in an empty range', () => {
    render0('appointments', []);
    expect(screen.getByText('No appointments match this view.')).toBeInTheDocument();
  });

  it('stylists: lists name, salon and an active badge', () => {
    render0('stylists', [{id: 's1', values: {name: 'Mia', salon_name: 'Lime Studio', branch_count: 2, active: true, created_at: '2026-12-01T00:00:00Z'}}]);
    const row = within(screen.getByRole('row', {name: /Mia/}));
    expect(row.getByText('Lime Studio')).toBeInTheDocument();
    expect(row.getByText('Active')).toBeInTheDocument();
  });

  it('reports: shows the summary cards and export link, and suppresses the chart when every row is zero (only the note)', () => {
    render0('reports', [{id: 'd1', values: {period: '2026-12-01', revenue: '0.00', bookings: 0, new_salons: 0}}], {
      exportHref: '/dashboard/reports/export',
      data: {rows: [], metrics: [{label: 'Revenue (30 days)', value: '0.00'}, {label: 'Bookings (30 days)', value: 0}, {label: 'New salons (30 days)', value: 0}]},
    });
    expect(screen.getByText('Bookings (30 days)')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Export CSV'})).toHaveAttribute('href', '/dashboard/reports/export');
    expect(screen.getByText('No bookings in the last 30 days.')).toBeInTheDocument();
    // The contradictory pair is resolved: with all-zero rows the bar chart does not also render.
    expect(screen.queryByText('Bookings per day')).not.toBeInTheDocument();
  });

  it('reports: shows the chart and no zero-note when some rows have bookings', () => {
    render0('reports', [{id: 'd1', values: {period: '2026-12-01', revenue: '450.00', bookings: 2, new_salons: 1}}]);
    expect(screen.getByText('Bookings per day')).toBeInTheDocument();
    expect(screen.queryByText('No bookings in the last 30 days.')).not.toBeInTheDocument();
  });
});
