import {render, screen, within} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import {Screen} from './screens';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard'}));

const render0 = (slug: string, rows: object[], extra: Partial<Parameters<typeof Screen>[0]> = {}) =>
  render(<Screen slug={slug} data={{rows: rows as never}} basePath={`/dashboard/${slug}`} query={extra.query ?? {}} exportHref={extra.exportHref} />);

const appt = (id: string, status: string, customer: string) => ({id, values: {starts_at: '2026-12-10T09:30:00Z', salon_name: 'Lime Studio', stylist_name: 'Mia', customer_name: customer, services: 'Haircut', total: '450.00', status}});

describe('generic screens', () => {
  it('words the availability audit actions', () => {
    const rows = ['stylist_hours.replaced', 'stylist_day_off.created', 'stylist_day_off.deleted'].map((action, i) => ({id: String(i), values: {actor: 'Asha', action, target: 'stylist', created_at: '2026-12-30T10:00:00+00:00', changes: ''}}));
    render0('audit', rows);
    for (const label of ['Stylist hours changed', 'Stylist leave added', 'Stylist leave removed']) expect(screen.getAllByText(label).length).toBeGreaterThan(0);
  });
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

  it('reports: offers the date range and CSV export, with the daily table', () => {
    render0('reports', [{id: 'd1', values: {period: '2026-12-01', revenue: '450.00', bookings: 2, new_salons: 1}}], {exportHref: '/dashboard/reports/export'});
    expect(screen.getByRole('link', {name: 'Export CSV'})).toHaveAttribute('href', '/dashboard/reports/export');
    expect(screen.getByRole('row', {name: /1 Dec 2026/})).toHaveTextContent('₹450');
  });
});
