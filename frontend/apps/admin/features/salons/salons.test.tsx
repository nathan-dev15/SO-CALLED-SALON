import {fireEvent, render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {changeOwnerEmail, changeStatus, createSalon, resendInvitation, setApproval, updateSalon} from './actions';
import {Salons} from './salons';

vi.mock('./actions', () => ({changeOwnerEmail: vi.fn(), createSalon: vi.fn(), updateSalon: vi.fn(), setApproval: vi.fn(), changeStatus: vi.fn(), resendInvitation: vi.fn()}));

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
  for (const action of [changeOwnerEmail, createSalon, updateSalon, setApproval, changeStatus, resendInvitation]) {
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

  it('asks before withdrawing approval, and Cancel changes nothing', async () => {
    render(<Salons rows={rows} canWrite />);
    await userEvent.click(salon('Ivory Spa').getByRole('button', {name: 'Withdraw approval'}));
    expect(salon('Ivory Spa').getByText(/The public will no longer see this salon/)).toBeInTheDocument();
    expect(salon('Ivory Spa').getByRole('button', {name: 'Cancel'})).toHaveFocus();
    expect(setApproval).not.toHaveBeenCalled();

    await userEvent.keyboard('{Enter}');
    expect(salon('Ivory Spa').getByRole('button', {name: 'Withdraw approval'})).toHaveFocus();
    expect(salon('Ivory Spa').queryByRole('button', {name: 'Yes, withdraw'})).not.toBeInTheDocument();
    expect(setApproval).not.toHaveBeenCalled();
  });

  it('keeps the reply on screen when the salon changes state', async () => {
    vi.mocked(changeStatus).mockResolvedValue({ok: true, message: 'Salon approved.'});
    const {rerender} = render(<Salons rows={rows} canWrite />);
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Approve'}));
    await screen.findByText('Salon approved.');
    rerender(<Salons rows={[row('one', 'Lime Studio', 'approved', 'invited'), rows[1]]} canWrite />);
    expect(salon('Lime Studio').getByText('Salon approved.')).toBeInTheDocument();
    expect(salon('Lime Studio').getByRole('button', {name: 'Withdraw approval'})).toBeInTheDocument();
  });

  it('offers to change the owner email only before the invitation is accepted', () => {
    render(<Salons rows={rows} canWrite />);
    expect(salon('Lime Studio').getByRole('form', {name: 'Change owner email for Lime Studio', hidden: true})).toBeInTheDocument();
    expect(salon('Ivory Spa').queryByRole('form', {name: /Change owner email/, hidden: true})).not.toBeInTheDocument();
  });

  it('sends the new owner email, and keeps it when the change is refused', async () => {
    const refusal = 'This email address cannot be used for a salon owner.';
    vi.mocked(changeOwnerEmail).mockResolvedValue({ok: false, message: refusal});
    render(<Salons rows={rows} canWrite />);
    await userEvent.click(salon('Lime Studio').getByText('Edit details'));
    const form = within(salon('Lime Studio').getByRole('form', {name: 'Change owner email for Lime Studio'}));
    expect(form.getByText(/replaces the previous invitation/)).toBeInTheDocument();
    expect(form.getByLabelText('Owner email')).toHaveValue('one@example.test');

    fireEvent.change(form.getByLabelText('Owner email'), {target: {value: 'right@example.test'}});
    await userEvent.click(form.getByRole('button', {name: 'Change email'}));
    await screen.findByText(refusal);
    expect(form.getByLabelText('Owner email')).toHaveValue('right@example.test');
    const [id, , data] = vi.mocked(changeOwnerEmail).mock.lastCall!;
    expect([id, Object.fromEntries(data)]).toEqual(['one', {owner_email: 'right@example.test'}]);
  });

  it('approves, withdraws and resends the salon that was clicked', async () => {
    render(<Salons rows={rows} canWrite />);
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Approve'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['one', 'active']));
    await userEvent.click(salon('Ivory Spa').getByRole('button', {name: 'Withdraw approval'}));
    await userEvent.click(salon('Ivory Spa').getByRole('button', {name: 'Yes, withdraw'}));
    await vi.waitFor(() => expect(vi.mocked(setApproval).mock.lastCall!.slice(0, 2)).toEqual(['two', false]));
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Resend invitation'}));
    await vi.waitFor(() => expect(vi.mocked(resendInvitation).mock.lastCall![0]).toBe('one'));
  });

  it('rejects a pending salon only after a confirmation', async () => {
    render(<Salons rows={rows} canWrite />);
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Reject'}));
    expect(changeStatus).not.toHaveBeenCalled();
    await userEvent.click(salon('Lime Studio').getByRole('button', {name: 'Yes, reject'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['one', 'rejected']));
  });

  it('suspends an approved salon and reactivates a suspended one', async () => {
    render(<Salons rows={[rows[1], row('three', 'Jade Salon', 'suspended', 'active')]} canWrite />);
    expect(salon('Jade Salon').getByText('Suspended')).toBeInTheDocument();
    await userEvent.click(salon('Ivory Spa').getByRole('button', {name: 'Suspend'}));
    await userEvent.click(salon('Ivory Spa').getByRole('button', {name: 'Yes, suspend'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['two', 'suspended']));
    await userEvent.click(salon('Jade Salon').getByRole('button', {name: 'Reactivate'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['three', 'active']));
  });

  it('offers no status buttons to a read-only admin', () => {
    render(<Salons rows={rows} canWrite={false} />);
    for (const name of ['Approve', 'Reject', 'Suspend', 'Reactivate']) expect(screen.queryByRole('button', {name})).not.toBeInTheDocument();
  });
});
