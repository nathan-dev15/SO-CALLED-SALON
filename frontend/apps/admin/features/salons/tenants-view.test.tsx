import {act, fireEvent, render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {useState, type ReactNode} from 'react';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {changeOwnerEmail, changeStatus, newTemporaryPassword, resendInvitation, setApproval, updateSalon} from './actions';
import type {ListResult} from '../list/query';
import {parseQuery, toSearch} from './query';
import {TenantsView} from './tenants-view';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/tenants', useRouter: () => router}));
vi.mock('./actions', () => ({changeOwnerEmail: vi.fn(), updateSalon: vi.fn(), setApproval: vi.fn(), changeStatus: vi.fn(), resendInvitation: vi.fn(), newTemporaryPassword: vi.fn()}));
// jsdom has no native popover: a plain toggle stands in for it.
vi.mock('../../components/popover', () => ({
  Popover: ({label, trigger, children}: {label: string; trigger: ReactNode; children: (close: () => void) => ReactNode}) => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" aria-label={label} onClick={() => setOpen(!open)}>{trigger}</button>
        {open && <div role="group" aria-label={label}>{children(() => setOpen(false))}</div>}
      </>
    );
  },
}));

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

const row = (id: string, name: string, status: string, ownerStatus: string, extra: Record<string, string> = {}) => ({
  id,
  values: {name, owner_name: `${name} Owner`, owner_email: `${id}@example.test`, city: 'Chennai', area: 'Adyar', status, owner_status: ownerStatus, ...extra},
});
const lime = row('one', 'Lime Studio', 'pending', 'invited', {postal_code: '600020'});
const ivory = row('1a2b3c4d-0000-4000-8000-000000000000', 'Ivory Spa', 'approved', 'active', {plan: 'Pro'});
const options: ListResult['options'] = {
  status: [{value: 'approved', count: 1}, {value: 'pending', count: 1}, {value: 'closed', count: 0}],
  city: [{value: 'Chennai', count: 2}, {value: 'Kochi', count: 0}],
  plan: [{value: 'Pro', count: 1}, {value: '', count: 1}],
};

type Extra = {query?: Record<string, string | string[]>; result?: Partial<ListResult>; canWrite?: boolean};
const view = ({query = {}, result = {}, canWrite = true}: Extra = {}) => {
  const rows = result.rows ?? [lime, ivory];
  return render(<TenantsView query={parseQuery(query)} result={{rows, total: rows.length, all: rows.length, page: 1, options, ...result}} canWrite={canWrite} />);
};
const tab = (sheet: Awaited<ReturnType<typeof manage>>, name: string) => userEvent.click(sheet.getByRole('tab', {name}));
const manage = async (name: string) => {
  await userEvent.click(screen.getByRole('button', {name: `Manage ${name}`}));
  return within(screen.getByRole('dialog', {name}));
};
const more = async (name: string) => {
  await userEvent.click(screen.getByRole('button', {name: `More actions for ${name}`}));
  return within(screen.getByRole('group', {name: `More actions for ${name}`}));
};
const lastAddress = () => String(router.replace.mock.lastCall?.[0]);

beforeEach(() => {
  for (const action of [changeOwnerEmail, updateSalon, setApproval, changeStatus, resendInvitation]) {
    vi.mocked(action as typeof setApproval).mockResolvedValue({ok: true, message: 'Done.'});
  }
});

describe('manage tenants list', () => {
  it('shows shop, owner, plan, status and id, with no inline style', () => {
    const {container} = view();
    const first = within(screen.getByRole('row', {name: /Ivory Spa/}));
    for (const text of ['Adyar, Chennai · PIN pending', `${ivory.id}@example.test`, 'Pro', 'Active', '1A2B3C4D']) expect(first.getByText(text)).toBeInTheDocument();
    const second = within(screen.getByRole('row', {name: /Lime Studio/}));
    for (const text of ['Adyar, Chennai · PIN 600020', 'Invited, not yet accepted', 'No plan', 'Pending']) expect(second.getByText(text)).toBeInTheDocument();
    expect(screen.getByText('2 tenants')).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('says how many of all the salons match', () => {
    view({result: {total: 2, all: 9}});
    expect(screen.getByText('2 of 9 tenants')).toBeInTheDocument();
  });

  it('asks the server for another sort, and reverses the one in use', async () => {
    view({query: {sort: 'name'}});
    expect(screen.getByRole('columnheader', {name: /Shop/})).toHaveAttribute('aria-sort', 'ascending');
    await userEvent.click(screen.getByRole('button', {name: 'Shop'}));
    expect(lastAddress()).toBe('/dashboard/tenants?sort=name&dir=desc');
    await userEvent.selectOptions(screen.getByRole('combobox', {name: 'Sort by'}), 'plan');
    expect(lastAddress()).toBe('/dashboard/tenants?sort=plan');
  });

  it('searches after typing stops, and clears the search', async () => {
    view();
    await userEvent.type(screen.getByRole('textbox', {name: 'Search tenants'}), 'lime');
    await act(() => new Promise((resolve) => setTimeout(resolve, 400)));
    expect(lastAddress()).toBe('/dashboard/tenants?search=lime');
    await userEvent.click(screen.getByRole('button', {name: 'Clear search'}));
    expect(screen.getByRole('textbox', {name: 'Search tenants'})).toHaveValue('');
    expect(lastAddress()).toBe('/dashboard/tenants');
  });

  it('keeps the filters closed until asked, and applies a choice at once', async () => {
    view({query: {search: 'a'}});
    const toggle = screen.getByRole('button', {name: /Filters/});
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await userEvent.click(toggle);
    await userEvent.click(screen.getByRole('button', {name: 'Status: All statuses'}));
    await userEvent.click(screen.getByRole('checkbox', {name: /Pending/}));
    expect(lastAddress()).toBe('/dashboard/tenants?search=a&status=pending');
  });

  it('can filter to salons with no plan', async () => {
    view();
    await userEvent.click(screen.getByRole('button', {name: /Filters/}));
    await userEvent.click(screen.getByRole('button', {name: 'Plan: Any plan'}));
    await userEvent.click(screen.getByRole('button', {name: /No plan/}));
    expect(lastAddress()).toBe('/dashboard/tenants?plan=');
  });

  it('shows each filter in force as a tag that removes it', async () => {
    view({query: {status: ['pending', 'closed'], plan: ''}, result: {total: 1, all: 2, rows: [lime]}});
    expect(screen.getByRole('button', {name: /Filters/})).toHaveTextContent('3');
    expect(screen.getByRole('button', {name: 'Remove filter: Plan No plan'})).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', {name: 'Remove filter: Status Closed'}));
    expect(lastAddress()).toBe('/dashboard/tenants?status=pending&plan=');
    await userEvent.click(screen.getByRole('button', {name: 'Clear all'}));
    expect(lastAddress()).toBe('/dashboard/tenants');
  });

  it('numbers the pages and lets the page size change', async () => {
    view({query: {page: '2'}, result: {total: 25, all: 25, page: 2}});
    expect(screen.getByText('Showing 11–12 of 25')).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Page 2'})).toHaveAttribute('aria-current', 'page');
    await userEvent.click(screen.getByRole('button', {name: 'Page 3'}));
    expect(router.push.mock.lastCall![0]).toBe('/dashboard/tenants?page=3');
    await userEvent.selectOptions(screen.getByRole('combobox', {name: 'Rows per page'}), '50');
    expect(lastAddress()).toBe('/dashboard/tenants?per=50');
  });

  it('offers the whole list back when nothing matches', async () => {
    view({query: {search: 'zzz'}, result: {rows: [], total: 0, all: 2}});
    expect(screen.getByRole('heading', {name: 'No tenants found for “zzz”'})).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', {name: 'Show all tenants'}));
    expect(lastAddress()).toBe('/dashboard/tenants');
  });

  it('says so when there are no salons at all', () => {
    view({result: {rows: [], total: 0, all: 0}});
    expect(screen.getByRole('heading', {name: 'No salons yet.'})).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Show all tenants'})).not.toBeInTheDocument();
  });

  it('links each salon to its bookings and activity, and opens verification', async () => {
    view({result: {rows: [lime]}});
    const menu = await more('Lime Studio');
    expect(menu.getByRole('link', {name: 'Bookings'})).toHaveAttribute('href', '/dashboard/appointments?salon=one');
    expect(menu.getByRole('link', {name: 'Activity'})).toHaveAttribute('href', '/dashboard/audit?salon=one');
    await userEvent.click(menu.getByRole('button', {name: 'Verification'}));
    expect(within(screen.getByRole('dialog', {name: 'Verification: Lime Studio'})).getByRole('button', {name: 'Approve'})).toBeInTheDocument();
  });

  it('offers a read-only admin no way to change a salon', async () => {
    view({canWrite: false, result: {rows: [lime]}});
    expect(screen.queryByRole('button', {name: /Manage/})).not.toBeInTheDocument();
    const menu = await more('Lime Studio');
    expect(menu.queryByRole('button', {name: 'Verification'})).not.toBeInTheDocument();
  });
});

describe('managing one salon', () => {
  it('offers only the actions that fit each salon state', async () => {
    view();
    const pending = await manage('Lime Studio');
    for (const name of ['Approve', 'Reject', 'Resend invitation']) expect(pending.getByRole('button', {name})).toBeInTheDocument();
    await userEvent.click(pending.getByRole('button', {name: /Close/}));
    const approved = await manage('Ivory Spa');
    expect(approved.getByRole('button', {name: 'Suspend'})).toBeInTheDocument();
    expect(approved.getByRole('button', {name: 'Withdraw approval'})).toBeInTheDocument();
    expect(approved.queryByRole('button', {name: 'Resend invitation'})).not.toBeInTheDocument();
    expect(approved.queryByRole('tab', {name: 'Owner email'})).not.toBeInTheDocument();
  });

  it('keeps the edited values when saving fails', async () => {
    vi.mocked(updateSalon).mockResolvedValue({ok: false, message: 'Service unavailable. Try again.'});
    view();
    const sheet = await manage('Lime Studio');
    await tab(sheet, 'Edit details');
    const form = within(sheet.getByRole('form', {name: 'Edit Lime Studio'}));
    await userEvent.clear(form.getByLabelText('City'));
    await userEvent.type(form.getByLabelText('City'), 'Salem');
    await userEvent.click(form.getByRole('button', {name: 'Save'}));
    await screen.findByText('Service unavailable. Try again.');
    expect(form.getByLabelText('City')).toHaveValue('Salem');
    expect(vi.mocked(updateSalon).mock.lastCall![0]).toBe('one');
  });

  it('asks before withdrawing approval', async () => {
    view();
    const sheet = await manage('Ivory Spa');
    await userEvent.click(sheet.getByRole('button', {name: 'Withdraw approval'}));
    expect(setApproval).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, withdraw'}));
    await vi.waitFor(() => expect(vi.mocked(setApproval).mock.lastCall!.slice(0, 2)).toEqual([ivory.id, false]));
  });

  it('sends a new owner email for an unaccepted invitation', async () => {
    view();
    const sheet = await manage('Lime Studio');
    await tab(sheet, 'Owner email');
    const form = within(sheet.getByRole('form', {name: 'Change owner email for Lime Studio'}));
    fireEvent.change(form.getByLabelText('Owner email'), {target: {value: 'right@example.test'}});
    await userEvent.click(form.getByRole('button', {name: 'Change email'}));
    await vi.waitFor(() => expect(vi.mocked(changeOwnerEmail).mock.lastCall![0]).toBe('one'));
  });

  it('approves and resends the pending salon, and rejects only after a confirmation', async () => {
    view();
    const sheet = await manage('Lime Studio');
    await userEvent.click(sheet.getByRole('button', {name: 'Approve'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['one', 'active']));
    await userEvent.click(sheet.getByRole('button', {name: 'Resend invitation'}));
    await vi.waitFor(() => expect(vi.mocked(resendInvitation).mock.lastCall![0]).toBe('one'));
    await userEvent.click(sheet.getByRole('button', {name: 'Reject'}));
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, reject'}));
    await vi.waitFor(() => expect(vi.mocked(changeStatus).mock.lastCall!.slice(0, 2)).toEqual(['one', 'rejected']));
  });
});

describe('the address of a list', () => {
  it('round-trips, and drops what the API would refuse', () => {
    const query = parseQuery({status: ['pending', 'nonsense'], city: ['Chennai'], invite: 'sent', sort: 'price', per: '7', page: '-1'});
    expect(toSearch(query)).toBe('?status=pending&city=Chennai');
    expect(toSearch(parseQuery({}))).toBe('');
  });
});

describe('a new temporary password', () => {
  it.each([['temporary', 1], ['active', 0], ['invited', 0]])('is offered for an owner who is %s: %i', async (owner, buttons) => {
    view({result: {rows: [row('one', 'Lime Studio', 'approved', owner)]}});
    const sheet = await manage('Lime Studio');
    expect(sheet.queryAllByRole('button', {name: 'New temporary password'})).toHaveLength(buttons);
  });
});
