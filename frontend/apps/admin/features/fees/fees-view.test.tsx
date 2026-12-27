import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, describe, expect, it, vi} from 'vitest';
import {saveSlab, setWaiver} from './actions';
import {FeesView} from './fees-view';
import {SlabDialog} from './slab-dialog';

vi.mock('./actions', () => ({saveSlab: vi.fn(), deleteSlab: vi.fn(), setWaiver: vi.fn()}));

beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) { this.setAttribute('open', ''); };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

const slabs = [
  {id: 'a', values: {from_amount: '0.00', fee: '30.00'}},
  {id: 'b', values: {from_amount: '200.00', fee: '40.00'}},
  {id: 'c', values: {from_amount: '500.00', fee: '50.00'}},
];

describe('platform fees', () => {
  it('shows each slab with its fee and derived range', () => {
    render(<FeesView slabs={slabs} waiver canWrite />);
    const cards = screen.getAllByRole('listitem');
    expect(cards).toHaveLength(3);
    expect(within(cards[0]!).getByRole('heading', {name: 'Slab 1'})).toBeInTheDocument();
    expect(cards[0]).toHaveTextContent('₹30');
    expect(cards[0]).toHaveTextContent('₹0 to below ₹200');
    expect(cards[1]).toHaveTextContent('₹200 to below ₹500');
    expect(cards[2]).toHaveTextContent('₹500 and above');
    expect(screen.getAllByRole('button', {name: /^Edit fee/})).toHaveLength(3);
  });

  it('offers no delete for the slab that starts at 0', () => {
    render(<FeesView slabs={slabs} waiver canWrite />);
    const cards = screen.getAllByRole('listitem');
    expect(within(cards[0]!).queryByRole('button', {name: /Delete/})).toBeNull();
    expect(within(cards[1]!).getByRole('button', {name: 'Delete slab 2'})).toBeInTheDocument();
  });

  it('asks before deleting', async () => {
    render(<FeesView slabs={slabs} waiver canWrite />);
    await userEvent.click(screen.getByRole('button', {name: 'Delete slab 3'}));
    expect(screen.getByRole('form', {name: 'Confirm deleting slab 3'})).toHaveTextContent('₹500 and above');
  });

  it('says the waiver is active and that nothing is charged', () => {
    render(<FeesView slabs={slabs} waiver canWrite />);
    const panel = screen.getByRole('region', {name: 'Launch waiver'});
    expect(panel).toHaveTextContent('Active');
    expect(panel).toHaveTextContent('100% platform fee waived. No reward or membership consumption.');
    expect(panel).toHaveTextContent(/Fee collection is disabled in the MVP.*nothing is charged/);
  });

  it('switches an off waiver on, once', async () => {
    vi.mocked(setWaiver).mockReset().mockResolvedValue({ok: true, message: 'Launch waiver turned on.'});
    render(<FeesView slabs={slabs} waiver={false} canWrite />);
    expect(screen.getByRole('region', {name: 'Launch waiver'})).toHaveTextContent('Off');
    await userEvent.click(screen.getByRole('button', {name: 'Turn waiver on'}));
    await screen.findByText('Launch waiver turned on.');
    expect(vi.mocked(setWaiver).mock.calls[0]![0]).toBe(true);
  });

  it('gives a read-only admin no controls', () => {
    render(<FeesView slabs={slabs} waiver canWrite={false} />);
    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('slab pop-up', () => {
  it('does not send the start of the 0 slab', async () => {
    vi.mocked(saveSlab).mockReset().mockResolvedValue({ok: true, message: 'Slab saved.'});
    render(<SlabDialog slab={slabs[0]!} number={1} />);
    await userEvent.click(screen.getByRole('button', {name: 'Edit fee for slab 1'}));
    expect(screen.getByLabelText(/Starting amount/)).toBeDisabled();
    await userEvent.click(screen.getByRole('button', {name: 'Save'}));
    await screen.findByText('Slab saved.');
    const data = vi.mocked(saveSlab).mock.calls[0]![2];
    expect([...data.keys()]).toEqual(['fee']);
  });

  async function fill() {
    render(<SlabDialog />);
    await userEvent.click(screen.getByRole('button', {name: 'Add slab'}));
    await userEvent.type(screen.getByLabelText(/Starting amount/), '900');
    await userEvent.type(screen.getByLabelText(/^Fee/), '60');
    return screen.getAllByRole('button', {name: 'Add slab'})[1]!;
  }

  it('cannot add the same slab again after it was saved', async () => {
    vi.mocked(saveSlab).mockReset().mockResolvedValue({ok: true, message: 'Slab added.'});
    const add = await fill();
    await userEvent.click(add);
    await screen.findByText('Slab added.');
    expect(add).toBeDisabled();
  });

  // Last: React holds every later action behind one that never answers.
  it('sends one request however often Add is clicked', async () => {
    vi.mocked(saveSlab).mockReset().mockImplementation(() => new Promise<never>(() => {}));
    const add = await fill();
    for (let i = 0; i < 3; i++) await userEvent.click(add);
    expect(add).toBeDisabled();
    expect(saveSlab).toHaveBeenCalledTimes(1);
  });
});
