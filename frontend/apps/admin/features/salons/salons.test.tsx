import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {createSalon, resendInvitation, setApproval, updateSalon} from './actions';
import {Salons} from './salons';

vi.mock('./actions', () => ({createSalon: vi.fn(), updateSalon: vi.fn(), setApproval: vi.fn(), resendInvitation: vi.fn()}));

const row = (id: string, name: string, status: string, ownerStatus: string) => ({
  id,
  values: {name, owner_name: `${name} Owner`, owner_email: `${id}@example.test`, city: 'Chennai', area: 'Adyar', status, owner_status: ownerStatus},
});
const rows = [row('one', 'Lime Studio', 'pending', 'invited'), row('two', 'Ivory Spa', 'approved', 'active')];
const salon = (name: string) => within(screen.getByRole('article', {name}));
const addForm = () => within(screen.getByRole('form', {name: 'Add salon'}));
const typed = {'Salon name': 'New Salon', 'Owner name': 'New Owner', 'Owner email': 'new@example.test', City: 'Madurai', Area: 'Central'};

const fillAndCreate = async () => {
  for (const [label, text] of Object.entries(typed)) await userEvent.type(addForm().getByLabelText(label), text);
  await userEvent.click(addForm().getByRole('button', {name: 'Create salon'}));
};

beforeEach(() => {
  for (const action of [createSalon, updateSalon, setApproval, resendInvitation]) {
    vi.mocked(action as typeof setApproval).mockResolvedValue({ok: true, message: 'Done.'});
  }
});

describe('salons screen', () => {
  it('identifies each salon and offers only the actions that fit its state', () => {
    render(<Salons rows={rows} canWrite />);
    expect(salon('Lime Studio').getByText('Waiting for approval')).toBeInTheDocument();
    expect(salon('Lime Studio').getByText('Lime Studio Owner (one@example.test)')).toBeInTheDocument();
    expect(salon('Lime Studio').getByRole('button', {name: 'Approve'})).toBeInTheDocument();
    expect(salon('Lime Studio').getByRole('button', {name: 'Resend invitation'})).toBeInTheDocument();
    expect(salon('Ivory Spa').getByRole('button', {name: 'Withdraw approval'})).toBeInTheDocument();
    expect(salon('Ivory Spa').queryByRole('button', {name: 'Resend invitation'})).not.toBeInTheDocument();
  });

  it('shows no forms or buttons without the write permission', () => {
    render(<Salons rows={rows} canWrite={false} />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.getByRole('article', {name: 'Lime Studio'})).toBeInTheDocument();
  });

  it('says so when there are no salons, and still offers to add one', () => {
    render(<Salons rows={[]} canWrite />);
    expect(screen.getByText('No salons yet.')).toBeInTheDocument();
    expect(screen.getByRole('form', {name: 'Add salon'})).toBeInTheDocument();
  });

  it('keeps the typed values when creating fails', async () => {
    vi.mocked(createSalon).mockResolvedValue({ok: false, message: 'This owner email is already registered.'});
    render(<Salons rows={[]} canWrite />);
    await fillAndCreate();
    await screen.findByText('This owner email is already registered.');
    for (const [label, text] of Object.entries(typed)) expect(addForm().getByLabelText(label)).toHaveValue(text);
    expect(Object.fromEntries(vi.mocked(createSalon).mock.lastCall![1])).toMatchObject({name: 'New Salon', owner_email: 'new@example.test'});
  });

  it('limits the salon and owner names to 120 characters', () => {
    render(<Salons rows={[]} canWrite />);
    for (const label of ['Salon name', 'Owner name']) expect(addForm().getByLabelText(label)).toHaveAttribute('maxlength', '120');
  });

  it('clears the form once the salon is created', async () => {
    render(<Salons rows={[]} canWrite />);
    await fillAndCreate();
    await vi.waitFor(() => expect(addForm().getByLabelText('Salon name')).toHaveValue(''));
  });

  it('keeps the edited values when saving fails', async () => {
    vi.mocked(updateSalon).mockResolvedValue({ok: false, message: 'Service unavailable. Try again.'});
    render(<Salons rows={rows} canWrite />);
    const form = within(salon('Lime Studio').getByRole('form', {name: 'Edit Lime Studio', hidden: true}));
    await userEvent.click(salon('Lime Studio').getByText('Edit details'));
    await userEvent.clear(form.getByLabelText('City'));
    await userEvent.type(form.getByLabelText('City'), 'Salem');
    await userEvent.click(form.getByRole('button', {name: 'Save'}));
    await screen.findByText('Service unavailable. Try again.');
    expect(form.getByLabelText('City')).toHaveValue('Salem');
    expect(vi.mocked(updateSalon).mock.lastCall![0]).toBe('one');
  });

  it('approves, withdraws and resends the salon that was clicked', async () => {
    render(<Salons rows={rows} canWrite />);
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Approve'}));
    expect(vi.mocked(setApproval).mock.lastCall!.slice(0, 2)).toEqual(['one', true]);
    await userEvent.click(salon('Ivory Spa').getByRole('button', {name: 'Withdraw approval'}));
    await vi.waitFor(() => expect(vi.mocked(setApproval).mock.lastCall!.slice(0, 2)).toEqual(['two', false]));
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Resend invitation'}));
    await vi.waitFor(() => expect(vi.mocked(resendInvitation).mock.lastCall![0]).toBe('one'));
  });
});
