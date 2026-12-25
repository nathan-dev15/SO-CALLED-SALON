import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {Subscriptions} from './subscriptions';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/subscriptions'}));

const rows = [
  {id: 't1', values: {tenant_name: 'Lime Studio', plan_name: 'Starter', subscription_status: 'active', plan_id: 'p1'}},
  {id: 't2', values: {tenant_name: 'Ivory Spa', plan_name: '', subscription_status: 'trial', plan_id: ''}},
];
const salons = [{id: 't1', label: 'Lime Studio'}, {id: 't2', label: 'Ivory Spa'}];
const plans = [{id: 'p1', label: 'Starter'}, {id: 'p2', label: 'Pro'}];

describe('subscriptions screen', () => {
  it('assigns a plan from two selects (no typed UUIDs) and posts tenant_id + plan_id', async () => {
    const action = vi.fn(async (_previous: string, _form: FormData) => 'Saved.');
    render(<Subscriptions rows={rows} salons={salons} plans={plans} canWrite action={action} />);
    const form = within(screen.getByRole('form', {name: 'Assign a plan'}));
    await userEvent.selectOptions(form.getByLabelText('Salon'), 't2');
    await userEvent.selectOptions(form.getByLabelText('Plan'), 'p2');
    await userEvent.click(form.getByRole('button', {name: 'Assign plan'}));
    await vi.waitFor(() => expect(action).toHaveBeenCalled());
    expect(Object.fromEntries(action.mock.lastCall![1])).toEqual({tenant_id: 't2', plan_id: 'p2'});
  });

  it('shows the plan or a no-plan note, and a status badge', () => {
    render(<Subscriptions rows={rows} salons={salons} plans={plans} canWrite={false} action={vi.fn(async () => '')} />);
    expect(within(screen.getByRole('row', {name: /Ivory Spa/})).getByText('— no plan')).toBeInTheDocument();
    expect(within(screen.getByRole('row', {name: /Lime Studio/})).getByText('Active')).toBeInTheDocument();
  });
});
