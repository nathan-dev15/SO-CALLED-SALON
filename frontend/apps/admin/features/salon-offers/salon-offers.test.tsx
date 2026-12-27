import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {parseList} from '../list/query';
import {setModeration} from './actions';
import {SALON_OFFERS} from './query';
import {SalonOffersView} from './salon-offers';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/salon-offers', useRouter: () => router}));
vi.mock('./actions', () => ({setModeration: vi.fn()}));

const row = (id: string, name: string, values: Record<string, string>) => ({
  id,
  values: {name, salon_name: 'Lotus', services: 'Haircut', discount_type: 'fixed_price', value: '160.00', starts_on: '2026-12-26', ends_on: '2027-01-25', status: 'active', moderation: 'approved', ...values},
});
const rows = [row('s1', 'Fresh Cut Special', {}), row('s2', 'Old deal', {discount_type: 'percent', value: '15.00', moderation: 'blocked'})];
const view = (canWrite = true, items = rows) =>
  render(<SalonOffersView query={parseList(SALON_OFFERS, {})} result={{rows: items, total: items.length, all: items.length, page: 1, options: {}}} canWrite={canWrite} />);
const line = (name: string) => within(screen.getByRole('row', {name: new RegExp(name)}));

beforeEach(() => {
  vi.mocked(setModeration).mockReset().mockResolvedValue({ok: true, message: 'Done.'});
});

describe('salon offers list', () => {
  it('shows the offer, its salon, services, price, validity and status', () => {
    view();
    const first = line('Fresh Cut Special');
    for (const text of ['Lotus', 'Haircut', '₹160', '2026-12-26 – 2027-01-25', 'Active']) expect(first.getByText(text)).toBeInTheDocument();
    expect(line('Old deal').getByText('15% off')).toBeInTheDocument();
    expect(line('Old deal').getByText('Blocked')).toBeInTheDocument();
  });

  it('explains why there is nothing yet', () => {
    view(true, []);
    expect(screen.getByRole('heading', {name: 'No salon offers yet.'})).toBeInTheDocument();
    expect(screen.getByText(/Salons cannot create offers yet/)).toBeInTheDocument();
  });

  it('never creates or edits, and a read-only admin cannot block', () => {
    view(false);
    expect(screen.queryByRole('button', {name: /Block|Edit|Create|Delete/})).not.toBeInTheDocument();
  });

  it('blocks only after confirming', async () => {
    view();
    await userEvent.click(line('Fresh Cut Special').getByRole('button', {name: 'Block'}));
    expect(setModeration).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', {name: 'Yes, block'}));
    await vi.waitFor(() => expect(vi.mocked(setModeration).mock.lastCall!.slice(0, 2)).toEqual(['s1', 'blocked']));
  });

  it('unblocks once however often the button is clicked', async () => {
    vi.mocked(setModeration).mockImplementation(() => new Promise<never>(() => {}));
    view();
    const unblock = line('Old deal').getByRole('button', {name: 'Unblock Old deal'});
    for (let i = 0; i < 3; i++) await userEvent.click(unblock);
    expect(setModeration).toHaveBeenCalledTimes(1);
    expect(vi.mocked(setModeration).mock.lastCall!.slice(0, 2)).toEqual(['s2', 'approved']);
  });
});
