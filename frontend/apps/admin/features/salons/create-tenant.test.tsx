import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {createSalon} from './actions';
import {CreateTenant} from './create-tenant';

vi.mock('./actions', () => ({createSalon: vi.fn()}));

const typed = {'Shop name': 'New Salon', Locality: 'Adyar', 'PIN code': '600020', 'Owner name': 'New Owner', 'Owner email': 'new@example.test'};
const fillAndSave = async () => {
  for (const [label, text] of Object.entries(typed)) await userEvent.type(screen.getByLabelText(label), text);
  await userEvent.selectOptions(screen.getByLabelText('Subscription plan'), 'p1');
  await userEvent.click(screen.getByRole('button', {name: 'Save tenant'}));
};
const open = () => render(<CreateTenant plans={[{id: 'p1', label: 'Basic'}]} />);

beforeEach(() => vi.mocked(createSalon).mockReset());

describe('create tenant', () => {
  it('asks for the shop and the owner, never a password, with no inline style', () => {
    const {container} = open();
    for (const label of ['Shop name', 'Street / building address', 'Locality', 'City', 'State', 'PIN code', 'Shop phone', 'Owner name', 'Owner email', 'Subscription plan', 'Tenant status'])
      expect(screen.getByLabelText(label)).toBeInTheDocument();
    expect(container.querySelector('input[type=password]')).toBeNull();
    expect(container.querySelector('[style]')).toBeNull();
    expect(screen.getByLabelText('City')).toHaveValue('Chennai');
    expect(screen.getByLabelText('Tenant status')).toHaveValue('pending');
    expect(screen.getByRole('link', {name: 'Back to tenants'})).toHaveAttribute('href', '/dashboard/tenants');
  });

  it('says why there is no plan to choose', () => {
    const {unmount} = render(<CreateTenant plans={[]} />);
    expect(screen.getByRole('link', {name: 'Add a subscription plan'})).toHaveAttribute('href', '/dashboard/plans');
    unmount();
    render(<CreateTenant plans={null} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Plans could not be loaded');
  });

  it('keeps what was typed when saving fails', async () => {
    vi.mocked(createSalon).mockResolvedValue({ok: false, message: 'This owner email is already registered.'});
    open();
    await fillAndSave();
    await screen.findByText('This owner email is already registered.');
    for (const [label, text] of Object.entries(typed)) expect(screen.getByLabelText(label)).toHaveValue(text);
    expect(Object.fromEntries(vi.mocked(createSalon).mock.lastCall![1])).toMatchObject({name: 'New Salon', postal_code: '600020', plan_id: 'p1', status: 'pending', state: 'Tamil Nadu'});
  });

  it('clears the form once the salon is created', async () => {
    vi.mocked(createSalon).mockResolvedValue({ok: true, message: 'Salon created.'});
    open();
    await fillAndSave();
    await screen.findByText('Salon created.');
    expect(screen.getByLabelText('Shop name')).toHaveValue('');
    expect(screen.getByLabelText('City')).toHaveValue('Chennai');
  });
});
