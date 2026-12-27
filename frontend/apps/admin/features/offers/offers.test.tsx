import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {parseList} from '../list/query';
import {deleteOffer, saveOffer} from './actions';
import {CreateOffer, OffersView} from './offers';
import {OFFERS} from './query';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/offers', useRouter: () => router}));
vi.mock('./actions', () => ({saveOffer: vi.fn(), deleteOffer: vi.fn()}));

beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
  };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

const row = (id: string, name: string, values: Record<string, string>) => ({
  id,
  values: {name, eligibility: 'Chennai', discount_type: 'amount', value: '10.00', starts_on: '2026-12-26', ends_on: '2027-01-25', status: 'draft', ...values},
});
const rows = [
  row('o1', 'Pongal offer', {}),
  row('o2', 'Launch waiver', {discount_type: 'percent', value: '100.00', status: 'active'}),
  row('o3', 'Flat price', {discount_type: 'fixed_price', value: '199.00', status: 'paused'}),
];
const view = (canWrite = true, items = rows) =>
  render(<OffersView query={parseList(OFFERS, {})} result={{rows: items, total: items.length, all: items.length, page: 1, options: {}}} canWrite={canWrite} />);
const edit = async (name: string) => {
  await userEvent.click(screen.getByRole('button', {name: `Edit ${name}`}));
  return within(screen.getByRole('dialog', {name: `Edit ${name}`}));
};
const never = () => new Promise<never>(() => {});

beforeEach(() => {
  for (const action of [saveOffer, deleteOffer]) vi.mocked(action as typeof saveOffer).mockReset().mockResolvedValue({ok: true, message: 'Done.'});
});

describe('offers list', () => {
  it('words the benefit from the discount and shows the status', () => {
    view();
    const pongal = within(screen.getByRole('row', {name: /Pongal offer/}));
    expect(pongal.getByText('₹10 off')).toBeInTheDocument();
    expect(pongal.getByText('Draft')).toBeInTheDocument();
    expect(pongal.getByText('Chennai')).toBeInTheDocument();
    expect(screen.getByText('100% off')).toBeInTheDocument();
    expect(screen.getByText('₹199 fixed price')).toBeInTheDocument();
  });

  it('says so when there are none', () => {
    view(true, []);
    expect(screen.getByRole('heading', {name: 'No offers yet.'})).toBeInTheDocument();
  });

  it('shows no write controls to a read-only admin', () => {
    view(false);
    expect(screen.queryByRole('button', {name: /^Edit/})).not.toBeInTheDocument();
  });
});

describe('changing offers', () => {
  it('creates an offer once however often the button is clicked', async () => {
    vi.mocked(saveOffer).mockImplementation(never);
    render(<CreateOffer />);
    await userEvent.click(screen.getByRole('button', {name: 'Create offer'}));
    const sheet = within(screen.getByRole('dialog', {name: 'Create offer'}));
    await userEvent.type(sheet.getByLabelText('Name'), 'Diwali');
    await userEvent.type(sheet.getByLabelText('Discount value'), '10');
    await userEvent.type(sheet.getByLabelText('Start date'), '2026-12-26');
    await userEvent.type(sheet.getByLabelText('End date'), '2027-01-25');
    const save = sheet.getByRole('button', {name: 'Save offer'});
    for (let i = 0; i < 3; i++) await userEvent.click(save);
    expect(saveOffer).toHaveBeenCalledTimes(1);
    const [id, , form] = vi.mocked(saveOffer).mock.lastCall!;
    expect(id).toBeUndefined();
    expect(Object.fromEntries(form)).toMatchObject({name: 'Diwali', discount_type: 'percent', value: '10', status: 'draft'});
  });

  it('offers Draft and Active to a draft, Active and Paused afterwards', async () => {
    view();
    const statuses = (sheet: Awaited<ReturnType<typeof edit>>) => within(sheet.getByLabelText('Status')).getAllByRole('option').map((o) => o.textContent);
    expect(statuses(await edit('Pongal offer'))).toEqual(['Draft', 'Active']);
    await userEvent.click(screen.getByRole('button', {name: 'Close Edit Pongal offer'}));
    expect(statuses(await edit('Launch waiver'))).toEqual(['Active', 'Paused']);
  });

  it('deletes a draft only after confirming', async () => {
    view();
    const sheet = await edit('Pongal offer');
    await userEvent.click(sheet.getByRole('button', {name: 'Delete'}));
    expect(deleteOffer).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, delete'}));
    await vi.waitFor(() => expect(vi.mocked(deleteOffer).mock.lastCall![0]).toBe('o1'));
  });

  it('has no delete for an offer that has been active', async () => {
    view();
    expect((await edit('Launch waiver')).queryByRole('button', {name: 'Delete'})).not.toBeInTheDocument();
  });
});
