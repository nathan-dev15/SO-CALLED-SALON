import {render, screen, within} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import {MembershipsView} from './view';

vi.mock('./actions', () => ({savePlan: vi.fn(), activatePlan: vi.fn(), deletePlan: vi.fn()}));

const plan = (id: string, status: string, price = '399.00', duration_months = 12) => ({id, values: {price, credit_value: '500.00', duration_months, status}});
const rows = [plan('a', 'active'), plan('d', 'draft', '449.00', 6), plan('r', 'retired', '1.00')];

describe('customer memberships page', () => {
  it('shows the active pass beside its configuration, and only the drafts in the list', () => {
    render(<MembershipsView rows={rows} canWrite />);
    const pass = screen.getByRole('region', {name: 'Annual pass'});
    expect(pass).toHaveTextContent('₹399 / year');
    expect(pass).toHaveTextContent('₹500 credits');
    expect(pass).toHaveTextContent('Purchases disabled during MVP.');
    expect(screen.getByLabelText('Price (INR)')).toHaveValue(399);
    expect(screen.getByLabelText('Credit value (INR)')).toHaveValue(500);
    expect(screen.getByLabelText('Duration (months)')).toHaveValue(12);
    expect(screen.getByRole('button', {name: 'Save plan draft'})).toBeEnabled();
    const drafts = screen.getByRole('region', {name: 'Plan drafts'});
    expect(within(drafts).getAllByRole('listitem')).toHaveLength(1);
    expect(drafts).toHaveTextContent('₹449 for 6 months');
  });

  it('offers no change to an admin who may only read', () => {
    render(<MembershipsView rows={rows} canWrite={false} />);
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByLabelText('Price (INR)')).toBeNull();
  });

  it('names a pass that does not run for a year by its months, and says when none is active', () => {
    const {rerender} = render(<MembershipsView rows={[plan('a', 'active', '199.00', 6)]} canWrite />);
    expect(screen.getByRole('region', {name: 'Membership pass'})).toHaveTextContent('₹199 / 6 months');
    expect(screen.getByText('No drafts.')).toBeInTheDocument();
    rerender(<MembershipsView rows={[]} canWrite />);
    expect(screen.getByText('No active plan.')).toBeInTheDocument();
  });
});
