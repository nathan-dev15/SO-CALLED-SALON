import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {Dashboard, PENDING_QUEUE} from './dashboard';
import type {Overview} from '../management/repository';

const counts = {salons_pending: 2, salons_active: 15, salons_suspended: 1, total_customers: 300, bookings_last_30_days: 450};
const trend = [{label: '2026-12-01', value: 4}, {label: '2026-12-02', value: 9}, {label: '2026-12-03', value: 2}];

describe('Dashboard', () => {
  it('shows the five KPIs and links the pending queue, with no inline style', () => {
    const {container} = render(<Dashboard overview={{counts, trend}} />);
    for (const label of ['Salons pending approval', 'Active salons', 'Suspended salons', 'Total customers', 'Bookings (last 30 days)']) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByText('15')).toBeInTheDocument();
    expect(screen.getAllByRole('link').some((a) => a.getAttribute('href') === PENDING_QUEUE)).toBe(true);
    expect(screen.getByText(/2 salons are waiting for approval/)).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('renders zero as a value, never a dash, and says nothing is waiting', () => {
    const zero: Overview = {counts: {salons_pending: 0, salons_active: 0, salons_suspended: 0, total_customers: 0, bookings_last_30_days: 0}, trend};
    render(<Dashboard overview={zero} />);
    expect(screen.getAllByText('0').length).toBeGreaterThanOrEqual(5);
    expect(screen.getByText(/Nothing is waiting/)).toBeInTheDocument();
  });

  it('shows one alert and skeletons, not five broken cards, when the counts cannot be read', () => {
    render(<Dashboard overview={{counts: null, trend: []}} />);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.queryByText('Active salons')).not.toBeInTheDocument();
  });
});
