import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {createSalon, sendOwnerCode, verifyOwnerCode} from './actions';
import {CreateTenant} from './create-tenant';

vi.mock('./actions', () => ({createSalon: vi.fn(), sendOwnerCode: vi.fn(), verifyOwnerCode: vi.fn()}));

const typed = {'Shop name': 'New Salon', Locality: 'Adyar', 'PIN code': '600020', 'Owner name': 'New Owner', 'Owner email': 'new@example.test'};
const verify = async () => {
  await userEvent.click(screen.getByRole('button', {name: 'Send code'}));
  await userEvent.type(await screen.findByLabelText('6-digit code'), '123456');
  await userEvent.click(screen.getByRole('button', {name: 'Verify'}));
  await screen.findByText('Email verified', {selector: 'span'});
};
const fillAndSave = async () => {
  for (const [label, text] of Object.entries(typed)) await userEvent.type(screen.getByLabelText(label), text);
  await userEvent.selectOptions(screen.getByLabelText('Category'), 'c1');
  await verify();
  await userEvent.selectOptions(screen.getByLabelText('Subscription plan'), 'p1');
  await userEvent.click(screen.getByRole('button', {name: 'Save tenant'}));
};
const categories = [{id: 'c1', label: 'Spa'}];
const open = () => render(<CreateTenant categories={categories} plans={[{id: 'p1', label: 'Basic'}]} />);

beforeEach(() => {
  vi.mocked(createSalon).mockReset();
  vi.mocked(sendOwnerCode).mockReset().mockResolvedValue({ok: true, id: 'code1', message: 'Code requested.'});
  vi.mocked(verifyOwnerCode).mockReset().mockResolvedValue({ok: true, message: 'Email verified.'});
});

describe('create tenant', () => {
  it('asks for the shop and the owner, never a password, with no inline style', () => {
    const {container} = open();
    for (const label of ['Shop name', 'Category', 'Street / building address', 'Locality', 'City', 'State', 'PIN code', 'Shop phone', 'Owner name', 'Owner email', 'Subscription plan', 'Tenant status'])
      expect(screen.getByLabelText(label)).toBeInTheDocument();
    expect(container.querySelector('input[type=password]')).toBeNull();
    expect(container.querySelector('[style]')).toBeNull();
    expect(screen.getByLabelText('City')).toHaveValue('Chennai');
    expect(screen.getByLabelText('Shop phone')).toHaveValue('+91 ');
    expect(screen.getByLabelText('Tenant status')).toHaveValue('pending');
    expect(screen.getByRole('link', {name: 'Back to tenants'})).toHaveAttribute('href', '/dashboard/tenants');
  });

  it('says why there is no plan to choose', () => {
    const {unmount} = render(<CreateTenant categories={categories} plans={[]} />);
    expect(screen.getByRole('link', {name: 'Add a subscription plan'})).toHaveAttribute('href', '/dashboard/plans');
    unmount();
    render(<CreateTenant categories={categories} plans={null} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Plans could not be loaded');
  });

  it('saves only after the email is verified, and Change email takes that back', async () => {
    open();
    expect(screen.getByRole('button', {name: 'Save tenant'})).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Owner name'), 'New Owner');
    await userEvent.type(screen.getByLabelText('Owner email'), 'new@example.test');
    await verify();
    expect(screen.getByLabelText('Owner email')).toHaveAttribute('readonly');
    expect(screen.getByRole('button', {name: 'Save tenant'})).toBeEnabled();
    await userEvent.click(screen.getByRole('button', {name: 'Change email'}));
    expect(screen.getByRole('button', {name: 'Save tenant'})).toBeDisabled();
    expect(screen.getByLabelText('Owner email')).not.toHaveAttribute('readonly');
  });

  it('shows the login address, email and temporary password with copy buttons', async () => {
    vi.mocked(createSalon).mockResolvedValue({ok: true, message: 'Tenant created.', access: {loginUrl: 'https://salon.example/partner/login', email: 'new@example.test', password: 'Abcd2345Abcd2345'}});
    open();
    await fillAndSave();
    expect(await screen.findByText('Abcd2345Abcd2345')).toBeInTheDocument();
    expect(screen.getByText('https://salon.example/partner/login')).toBeInTheDocument();
    for (const label of ['Login URL', 'Email', 'Temporary password']) expect(screen.getByRole('button', {name: `Copy ${label}`})).toBeInTheDocument();
    // The button that saves is at the bottom; the password must not appear out of sight above it.
    expect(screen.getByRole('region', {name: 'Owner sign-in details'})).toHaveFocus();
  });

  it('says the owner keeps their password when none is returned', async () => {
    vi.mocked(createSalon).mockResolvedValue({ok: true, message: 'Tenant created.', access: {loginUrl: 'https://salon.example/partner/login', email: 'new@example.test', password: null}});
    open();
    await fillAndSave();
    expect(await screen.findByText(/keeps it/)).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Copy Temporary password'})).not.toBeInTheDocument();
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

describe('the owner email code', () => {
  const owner = async () => {
    await userEvent.type(screen.getByLabelText('Owner name'), 'New Owner');
    await userEvent.type(screen.getByLabelText('Owner email'), 'new@example.test');
  };

  it('offers Send again once a code was requested', async () => {
    open();
    await owner();
    await userEvent.click(screen.getByRole('button', {name: 'Send code'}));
    expect(await screen.findByRole('button', {name: 'Send again'})).toBeInTheDocument();
    expect(screen.getByText('Code requested.')).toBeInTheDocument();
  });

  it('drops the requested code when the email is changed, so it cannot verify another address', async () => {
    open();
    await owner();
    await userEvent.click(screen.getByRole('button', {name: 'Send code'}));
    await screen.findByLabelText('6-digit code');
    await userEvent.type(screen.getByLabelText('Owner email'), 'm');
    expect(screen.queryByLabelText('6-digit code')).not.toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Send code'})).toBeInTheDocument();
    expect(screen.queryByText('Code requested.')).not.toBeInTheDocument();
  });

  it('asks once when Send code is clicked twice', async () => {
    vi.mocked(sendOwnerCode).mockReturnValue(new Promise(() => {}));
    open();
    await owner();
    await userEvent.dblClick(screen.getByRole('button', {name: 'Send code'}));
    expect(sendOwnerCode).toHaveBeenCalledTimes(1);
  });
});
