import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {parseList, type Item} from '../list/query';
import {setReviewStatus} from './actions';
import {REVIEWS} from './query';
import {ReviewsView} from './reviews';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/reviews', useRouter: () => router}));
vi.mock('./actions', () => ({setReviewStatus: vi.fn()}));

const review = (id: string, customer: string, status: string, body: string): Item => ({
  id,
  // 20:00 UTC is already the next day in India.
  values: {body, customer_name: customer, salon_name: 'Lotus', rating: 4, status, created_at: '2026-12-20T20:00:00+00:00'},
});
const rows = [review('a', 'Asha', 'visible', 'Lovely cut'), review('b', 'Bala', 'hidden', '')];
const show = (canWrite = true, shown = rows) =>
  render(<ReviewsView query={parseList(REVIEWS, {})} canWrite={canWrite} result={{rows: shown, total: shown.length, all: shown.length, page: 1, options: {}}} />);

beforeEach(() => {
  vi.mocked(setReviewStatus).mockResolvedValue({ok: true, message: 'Done.'});
});

describe('review moderation', () => {
  it('lists each review with its India date and status', () => {
    const {container} = show();
    const asha = within(screen.getByRole('row', {name: /Asha/}));
    for (const text of ['Lovely cut', 'Lotus', '4 of 5', 'Visible']) expect(asha.getByText(text)).toBeInTheDocument();
    expect(asha.getByText(/21 Dec 2026/)).toBeInTheDocument();
    const bala = within(screen.getByRole('row', {name: /Bala/}));
    expect(bala.getByText('No written comment')).toBeInTheDocument();
    expect(bala.getByText('Hidden')).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('asks before hiding', async () => {
    show();
    await userEvent.click(within(screen.getByRole('row', {name: /Asha/})).getByRole('button', {name: 'Hide'}));
    expect(setReviewStatus).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', {name: 'Yes, hide'}));
    expect(vi.mocked(setReviewStatus).mock.lastCall!.slice(0, 2)).toEqual(['a', 'hidden']);
  });

  it('restores a hidden review', async () => {
    show();
    await userEvent.click(screen.getByRole('button', {name: 'Restore'}));
    expect(vi.mocked(setReviewStatus).mock.lastCall!.slice(0, 2)).toEqual(['b', 'visible']);
  });

  it('gives a reader no action', () => {
    show(false);
    expect(screen.queryByRole('button', {name: /Hide|Restore/})).toBeNull();
  });

  it('is honest that there are no reviews yet', () => {
    show(true, []);
    expect(screen.getByRole('heading', {name: 'No reviews yet.'})).toBeInTheDocument();
    expect(screen.getByText(/Customers cannot write reviews yet/)).toBeInTheDocument();
  });
});
