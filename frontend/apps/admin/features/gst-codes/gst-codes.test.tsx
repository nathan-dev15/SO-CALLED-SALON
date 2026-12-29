import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {AddGstCode, GstCodesView} from './gst-codes';
import {createGstCode, deleteGstCode, editGstCode, setGstCodeActive} from './actions';

vi.mock('./actions', () => ({
  createGstCode: vi.fn(),
  editGstCode: vi.fn(),
  setGstCodeActive: vi.fn(),
  deleteGstCode: vi.fn(),
}));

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

type Values = {code: string; name: string; description: string; rate: string; itc_allowed: boolean; used_for: 'salon_service' | 'platform_fee'; active: boolean};
const row = (id: string, over: Partial<Values> = {}): {id: string; values: Values} => ({
  id,
  values: {code: '999722', name: 'Facials', description: 'Skin care', rate: '5', itc_allowed: false, used_for: 'salon_service', active: true, ...over},
});
const rows = [
  row('g1'),
  row('g2', {code: '998314', name: 'SaaS fee', rate: '18', itc_allowed: true, used_for: 'platform_fee', active: false}),
];
const view = (canWrite = true, items = rows) => render(<GstCodesView codes={items} canWrite={canWrite} />);
const manage = async (label: string) => {
  await userEvent.click(screen.getByRole('button', {name: `Manage ${label}`}));
  return within(screen.getByRole('dialog', {name: label}));
};
const never = () => new Promise<never>(() => {});
const clickThrice = async (button: HTMLElement) => {
  for (let i = 0; i < 3; i++) await userEvent.click(button);
};

beforeEach(() => {
  for (const action of [createGstCode, editGstCode, setGstCodeActive, deleteGstCode]) {
    vi.mocked(action as typeof createGstCode).mockReset().mockResolvedValue({ok: true, message: 'Done.'});
  }
});

describe('GST codes list', () => {
  it('shows the code, name, rate, use, ITC and status of each row', () => {
    view();
    // Scope to the row's header and body cells: the closed drawer repeats some of this text (its title,
    // the select options), so a row-wide getByText would see duplicates.
    const first = screen.getByRole('row', {name: /999722/});
    expect(within(first).getByRole('rowheader')).toHaveTextContent('999722');
    const cells = within(first).getAllByRole('cell');
    expect(cells[0]).toHaveTextContent('Facials');
    expect(cells[1]).toHaveTextContent('5%');
    expect(cells[2]).toHaveTextContent('Salon service');
    expect(cells[3]).toHaveTextContent('No');
    expect(cells[4]).toHaveTextContent('Active');
    const second = screen.getByRole('row', {name: /998314/});
    expect(within(second).getByRole('rowheader')).toHaveTextContent('998314');
    const other = within(second).getAllByRole('cell');
    expect(other[0]).toHaveTextContent('SaaS fee');
    expect(other[1]).toHaveTextContent('18%');
    expect(other[2]).toHaveTextContent('Platform fee');
    expect(other[3]).toHaveTextContent('Yes');
    expect(other[4]).toHaveTextContent('Retired');
  });

  it('says so when there are none', () => {
    view(true, []);
    expect(screen.getByRole('heading', {name: /no gst codes/i})).toBeInTheDocument();
  });

  it('shows no write controls to a read-only admin', () => {
    view(false);
    expect(screen.queryByRole('button', {name: /Manage/})).not.toBeInTheDocument();
  });
});

describe('changing GST codes', () => {
  it('adds a code, then empties the form', async () => {
    render(<AddGstCode />);
    await userEvent.click(screen.getByRole('button', {name: 'Add GST code'}));
    await userEvent.type(screen.getByLabelText('Code'), '999723');
    await userEvent.type(screen.getByLabelText('Name'), 'Spa');
    await userEvent.type(screen.getByLabelText(/Rate/), '5');
    await userEvent.click(screen.getByRole('button', {name: 'Create GST code'}));
    await screen.findByText('Done.');
    expect(Object.fromEntries(vi.mocked(createGstCode).mock.lastCall![1])).toMatchObject({code: '999723', name: 'Spa'});
    expect(screen.getByLabelText('Code')).toHaveValue('');
  });

  it('edits a code', async () => {
    vi.mocked(editGstCode).mockImplementation(never);
    view();
    const save = (await manage('999722')).getByRole('button', {name: 'Save'});
    await clickThrice(save);
    expect(editGstCode).toHaveBeenCalledTimes(1);
    expect(vi.mocked(editGstCode).mock.lastCall![0]).toBe('g1');
  });

  it('retires an active code only after confirming', async () => {
    view();
    const sheet = await manage('999722');
    await userEvent.click(sheet.getByRole('button', {name: 'Retire'}));
    expect(setGstCodeActive).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, retire'}));
    await vi.waitFor(() => expect(vi.mocked(setGstCodeActive).mock.lastCall!.slice(0, 2)).toEqual(['g1', false]));
  });

  it('restores a retired code', async () => {
    vi.mocked(setGstCodeActive).mockImplementation(never);
    view();
    const restore = (await manage('998314')).getByRole('button', {name: 'Restore'});
    await clickThrice(restore);
    expect(setGstCodeActive).toHaveBeenCalledTimes(1);
    expect(vi.mocked(setGstCodeActive).mock.lastCall!.slice(0, 2)).toEqual(['g2', true]);
  });

  it('deletes a code only after confirming', async () => {
    view();
    const sheet = await manage('999722');
    await userEvent.click(sheet.getByRole('button', {name: 'Delete'}));
    expect(deleteGstCode).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: /Yes, delete|Delete GST code/}));
    await vi.waitFor(() => expect(vi.mocked(deleteGstCode).mock.lastCall![0]).toBe('g1'));
  });
});
