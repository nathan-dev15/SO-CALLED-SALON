import {fireEvent, render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {changeOwnerEmail, changeStatus, resendInvitation, setApproval, updateSalon} from './actions';
import {Salons} from './salons';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/tenants'}));
vi.mock('./actions', () => ({changeOwnerEmail: vi.fn(), updateSalon: vi.fn(), setApproval: vi.fn(), changeStatus: vi.fn(), resendInvitation: vi.fn()}));

// jsdom knows <dialog> but implements none of its behaviour; stand in for the browser, as packages/ui/drawer.test.tsx does.
beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
    this.querySelector<HTMLElement>('button, [href], input, select, textarea')?.focus();
  };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

const row = (id: string, name: string, status: string, ownerStatus: string) => ({
  id,
  values: {name, owner_name: `${name} Owner`, owner_email: `${id}@example.test`, city: 'Chennai', area: 'Adyar', status, owner_status: ownerStatus},
});
const rows = [row('one', 'Lime Studio', 'pending', 'invited'), row('two', 'Ivory Spa', 'approved', 'active')];
const manage = async (name: string) => {
  const salonRow = screen.getByRole('row', {name: new RegExp(name)});
  await userEvent.click(within(salonRow).getByRole('button', {name: 'Manage'}));
  return within(screen.getByRole('dialog', {name}));
};
beforeEach(() => {
  for (const action of [changeOwnerEmail, updateSalon, setApproval, changeStatus, resendInvitation]) {
    vi.mocked(action as typeof setApproval).mockResolvedValue({ok: true, message: 'Done.'});
  }
});

describe('salons screen', () => {
  it('lists each salon with its status, as a table and with no inline style', () => {
    const {container} = render(<Salons rows={rows} canWrite />);
    expect(within(screen.getByRole('row', {name: /Lime Studio/})).getByText('Pending')).toBeInTheDocument();
    expect(within(screen.getByRole('row', {name: /Ivory Spa/})).getByText('Active')).toBeInTheDocument();
    expect(within(screen.getByRole('row', {name: /Lime Studio/})).getByText('one@example.test')).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('offers only the actions that fit each salon state, inside its drawer', async () => {
    render(<Salons rows={rows} canWrite />);
    const pending = await manage('Lime Studio');
    expect(pending.getByRole('button', {name: 'Approve'})).toBeInTheDocument();
    expect(pending.getByRole('button', {name: 'Reject'})).toBeInTheDocument();
    expect(pending.getByRole('button', {name: 'Resend invitation'})).toBeInTheDocument();
    await userEvent.click(pending.getByRole('button', {name: /Close/}));

    const approved = await manage('Ivory Spa');
    expect(approved.getByRole('button', {name: 'Suspend'})).toBeInTheDocument();
    expect(approved.getByRole('button', {name: 'Withdraw approval'})).toBeInTheDocument();
    expect(approved.queryByRole('button', {name: 'Resend invitation'})).not.toBeInTheDocument();
  });

  it('shows no manage or add controls without the write permission', () => {
    render(<Salons rows={rows} canWrite={false} />);
    expect(screen.queryByRole('button', {name: 'Manage'})).not.toBeInTheDocument();
    expect(screen.queryByRole('form', {name: 'Add tenant'})).not.toBeInTheDocument();
    expect(screen.getByRole('row', {name: /Lime Studio/})).toBeInTheDocument();
  });

  it('says so when there are no salons, and still links to adding one', () => {
    render(<Salons rows={[]} canWrite />);
    expect(screen.getByText('No salons yet.')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Add tenant'})).toHaveAttribute('href', '/dashboard/tenants/new');
  });

  it('shows the PIN code, or that it is still to come', () => {
    render(<Salons rows={[{...rows[0]!, values: {...rows[0]!.values, postal_code: '600020'}}, rows[1]!]} canWrite />);
    expect(screen.getByText('Adyar, Chennai · PIN 600020')).toBeInTheDocument();
    expect(screen.getByText('Adyar, Chennai · PIN pending')).toBeInTheDocument();
  });

  it('keeps the edited values when saving fails', async () => {
    vi.mocked(updateSalon).mockResolvedValue({ok: false, message: 'Service unavailable. Try again.'});
    render(<Salons rows={rows} canWrite />);
    const sheet = await manage('Lime Studio');
    const form = within(sheet.getByRole('form', {name: 'Edit Lime Studio'}));
    await userEvent.clear(form.getByLabelText('City'));
    await userEvent.type(form.getByLabelText('City'), 'Salem');
    await userEvent.click(form.getByRole('button', {name: 'Save'}));
    await screen.findByText('Service unavailable. Try again.');
    expect(form.getByLabelText('City')).toHaveValue('Salem');
    expect(vi.mocked(updateSalon).mock.lastCall![0]).toBe('one');
  });

  it('asks before withdrawing approval, and Cancel changes nothing', async () => {
    render(<Salons rows={rows} canWrite />);
    const sheet = await manage('Ivory Spa');
    await userEvent.click(sheet.getByRole('button', {name: 'Withdraw approval'}));
    expect(sheet.getByText(/The public will no longer see this salon/)).toBeInTheDocument();
    expect(sheet.getByRole('button', {name: 'Cancel'})).toHaveFocus();
    expect(setApproval).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: 'Cancel'}));
    expect(sheet.queryByRole('button', {name: 'Yes, withdraw'})).not.toBeInTheDocument();
    expect(setApproval).not.toHaveBeenCalled();
  });

  it('offers to change the owner email only before the invitation is accepted', async () => {
    render(<Salons rows={rows} canWrite />);
    const invited = await manage('Lime Studio');
    expect(invited.getByRole('form', {name: 'Change owner email for Lime Studio'})).toBeInTheDocument();
    await userEvent.click(invited.getByRole('button', {name: /Close/}));
    const accepted = await manage('Ivory Spa');
    expect(accepted.queryByRole('form', {name: /Change owner email/})).not.toBeInTheDocument();
  });

  it('sends the new owner email, and keeps it when the change is refused', async () => {
    const refusal = 'This email address cannot be used for a salon owner.';
    vi.mocked(changeOwnerEmail).mockResolvedValue({ok: false, message: refusal});
    render(<Salons rows={rows} canWrite />);
    const sheet = await manage('Lime Studio');
    const form = within(sheet.getByRole('form', {name: 'Change owner email for Lime Studio'}));
    expect(form.getByLabelText('Owner email')).toHaveValue('one@example.test');
    fireEvent.change(form.getByLabelText('Owner email'), {target: {value: 'right@example.test'}});
    await userEvent.click(form.getByRole('button', {name: 'Change email'}));
    await screen.findByText(refusal);
    expect(form.getByLabelText('Owner email')).toHaveValue('right@example.test');
    const [id, , data] = vi.mocked(changeOwnerEmail).mock.lastCall!;
    expect([id, Object.fromEntries(data)]).toEqual(['one', {owner_email: 'right@example.test'}]);
  });

  it('approves and resends the pending salon that was managed', async () => {
    vi.mocked(changeStatus).mockResolvedValue({ok: true, message: 'Salon is active.'});
    render(<Salons rows={rows} canWrite />);
    const sheet = await manage('Lime Studio');
    await userEvent.click(sheet.getByRole('button', {name: 'Approve'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['one', 'active']));
    await screen.findByText('Salon is active.');
    await userEvent.click(sheet.getByRole('button', {name: 'Resend invitation'}));
    await vi.waitFor(() => expect(vi.mocked(resendInvitation).mock.lastCall![0]).toBe('one'));
  });

  it('withdraws approval of the salon that was managed, after confirming', async () => {
    render(<Salons rows={rows} canWrite />);
    const sheet = await manage('Ivory Spa');
    await userEvent.click(sheet.getByRole('button', {name: 'Withdraw approval'}));
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, withdraw'}));
    await vi.waitFor(() => expect(vi.mocked(setApproval).mock.lastCall!.slice(0, 2)).toEqual(['two', false]));
  });

  it('rejects a pending salon only after a confirmation', async () => {
    render(<Salons rows={rows} canWrite />);
    const sheet = await manage('Lime Studio');
    await userEvent.click(sheet.getByRole('button', {name: 'Reject'}));
    expect(changeStatus).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, reject'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['one', 'rejected']));
  });

  it('suspends an approved salon and reactivates a suspended one', async () => {
    render(<Salons rows={[rows[1], row('three', 'Jade Salon', 'suspended', 'active')]} canWrite />);
    expect(within(screen.getByRole('row', {name: /Jade Salon/})).getByText('Suspended')).toBeInTheDocument();
    const approved = await manage('Ivory Spa');
    await userEvent.click(approved.getByRole('button', {name: 'Suspend'}));
    await userEvent.click(approved.getByRole('button', {name: 'Yes, suspend'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['two', 'suspended']));
    await userEvent.click(approved.getByRole('button', {name: /Close/}));
    const suspended = await manage('Jade Salon');
    await userEvent.click(suspended.getByRole('button', {name: 'Reactivate'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['three', 'active']));
  });

  it('offers no manage control to a read-only admin', () => {
    render(<Salons rows={rows} canWrite={false} />);
    expect(screen.queryByRole('button', {name: 'Manage'})).not.toBeInTheDocument();
  });
});

describe('manage tenants layout', () => {
  it('counts the records and pages, with the ends disabled', () => {
    render(<Salons rows={rows} canWrite total={2} />);
    expect(screen.getByText('Showing 1–2 of 2 records')).toBeInTheDocument();
    expect(screen.getByText('Page 1 of 1')).toBeInTheDocument();
    for (const name of [/Previous/, /Next/]) expect(screen.getByRole('button', {name})).toBeDisabled();
  });

  it('sorts the shown rows by a column, both ways', async () => {
    render(<Salons rows={rows} canWrite />);
    const names = () => screen.getAllByRole('row').slice(1).map((r) => /Lime Studio|Ivory Spa/.exec(r.textContent!)![0]);
    const heading = screen.getByRole('button', {name: 'Shop / address'});
    await userEvent.click(heading);
    expect(names()).toEqual(['Ivory Spa', 'Lime Studio']);
    await userEvent.click(heading);
    expect(names()).toEqual(['Lime Studio', 'Ivory Spa']);
  });

  it('links each salon to its bookings and activity, and opens verification', async () => {
    render(<Salons rows={[rows[0]!]} canWrite />);
    expect(screen.getByRole('link', {name: 'Bookings'})).toHaveAttribute('href', '/dashboard/appointments?salon=one');
    expect(screen.getByRole('link', {name: 'Activity'})).toHaveAttribute('href', '/dashboard/audit?salon=one');
    await userEvent.click(screen.getByRole('button', {name: 'Verification'}));
    expect(within(screen.getByRole('dialog', {name: 'Verification: Lime Studio'})).getByRole('button', {name: 'Approve'})).toBeInTheDocument();
  });

  const listed = [{id: '1a2b3c4d-0000-4000-8000-000000000000', values: {...rows[1]!.values, plan: 'Pro'}}, rows[0]!];

  it('shows tenant id, shop with address, owner email, plan and status', () => {
    render(<Salons rows={listed} canWrite />);
    for (const name of ['Tenant ID', 'Shop / address', 'Owner email', 'Plan', 'Status', 'Actions'])
      expect(screen.getByRole('columnheader', {name})).toBeInTheDocument();
    const first = within(screen.getByRole('row', {name: /Ivory Spa/}));
    for (const text of ['1A2B3C4D', 'Adyar, Chennai · PIN pending', 'two@example.test', 'Pro', 'Active'])
      expect(first.getByText(text)).toBeInTheDocument();
  });

  it('filters by search, status and rows, and resets', () => {
    render(<Salons rows={listed} canWrite search="spa" status="pending" perPage={25} />);
    expect(screen.getByRole('searchbox', {name: 'Search'})).toHaveValue('spa');
    expect(screen.getByRole('combobox', {name: 'Status'})).toHaveValue('pending');
    expect(screen.getByRole('combobox', {name: 'Rows'})).toHaveValue('25');
    expect(screen.getByRole('link', {name: 'Reset'})).toHaveAttribute('href', '/dashboard/tenants');
  });

  it('folds the filters, still says how many are applied, and remembers the choice', async () => {
    window.localStorage.clear();
    const first = render(<Salons rows={listed} canWrite search="spa" status="pending" />);
    const toggle = screen.getByRole('button', {name: /Filters/});
    expect(toggle).toHaveTextContent('2 applied');
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
    first.unmount();
    render(<Salons rows={listed} canWrite />);
    expect(screen.getByRole('button', {name: /Filters/})).toHaveAttribute('aria-expanded', 'false');
    window.localStorage.clear();
  });

  it('clears the search box, and takes an applied search off the list', async () => {
    window.localStorage.clear();
    const submit = vi.spyOn(HTMLFormElement.prototype, 'requestSubmit').mockImplementation(() => {});
    const applied = render(<Salons rows={listed} canWrite search="spa" />);
    await userEvent.click(screen.getByRole('button', {name: 'Clear search'}));
    expect(screen.getByRole('searchbox', {name: 'Search'})).toHaveValue('');
    expect(submit).toHaveBeenCalledTimes(1);
    applied.unmount();

    render(<Salons rows={listed} canWrite />);
    expect(screen.queryByRole('button', {name: 'Clear search'})).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole('searchbox', {name: 'Search'}), 'lime');
    await userEvent.click(screen.getByRole('button', {name: 'Clear search'}));
    expect(screen.getByRole('searchbox', {name: 'Search'})).toHaveValue('');
    expect(submit).toHaveBeenCalledTimes(1);
    submit.mockRestore();
  });

  it('says which records are shown and links the pages either side', () => {
    render(<Salons rows={listed} canWrite offset={10} previousHref="/dashboard/tenants?a" nextHref="/dashboard/tenants?b" />);
    expect(screen.getByText('Showing 11–12')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: /Previous/})).toHaveAttribute('href', '/dashboard/tenants?a');
    expect(screen.getByRole('link', {name: /Next/})).toHaveAttribute('href', '/dashboard/tenants?b');
  });
});
