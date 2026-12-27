import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, describe, expect, it, vi} from 'vitest';
import {parseList, type Item} from '../list/query';
import {CampaignsView} from './campaigns';
import {CAMPAIGNS} from './query';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/campaigns', useRouter: () => router}));
vi.mock('./actions', () => ({saveDraft: vi.fn(), deleteDraft: vi.fn()}));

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

const at = '2026-12-20T09:30:00+00:00';
const referral: Item = {id: 'r1', values: {kind: 'referral', name: 'Referral policy', referrer_points: 500, friend_points: 400, invite_limit: 50, updated_at: at}};
const pack: Item = {id: 'p1', values: {kind: 'package', name: 'Five visits', services: 'Haircut', visits: 5, price: '1999.00', updated_at: at}};

const show = (canWrite = true, rows: Item[] = [referral, pack], draft: Item | null = referral) =>
  render(<CampaignsView query={parseList(CAMPAIGNS, {})} canWrite={canWrite} referral={draft} result={{rows, total: rows.length, all: rows.length, page: 1, options: {}}} />);

describe('growth and campaigns', () => {
  it('leads with the referral settings, then the draft cards and the deals link', () => {
    show();
    expect(screen.getAllByRole('heading', {level: 2}).map((h) => h.textContent).slice(0, 3)).toEqual(['Refer & earn campaign', 'Start a new draft', 'Saved drafts']);
    for (const name of ['Sponsored listings', 'Service packages', 'Last-minute deals']) {
      expect(screen.getByRole('heading', {level: 3, name})).toBeInTheDocument();
    }
    expect(screen.getByRole('link', {name: 'Manage service offers'})).toHaveAttribute('href', '/dashboard/salon-offers');
  });

  it('lists each draft with its type and configuration', () => {
    const {container} = show();
    const row = within(screen.getByRole('row', {name: /Five visits/}));
    expect(row.getByText('Service package')).toBeInTheDocument();
    expect(row.getByText(/5 visits · ₹1,999.* · Haircut/)).toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('shows the referral settings as an inactive draft', () => {
    show();
    const section = within(screen.getByRole('region', {name: 'Refer & earn campaign'}));
    expect(section.getByText('Draft / inactive')).toBeInTheDocument();
    for (const [label, value] of [['Referrer points', '500'], ['Friend points', '400'], ['Invite limit', '50']]) {
      expect(section.getByText(label!).nextElementSibling).toHaveTextContent(value!);
    }
    expect(section.getByText(/Reward grant and link issuance require/)).toBeInTheDocument();
  });

  it('opens the referral settings with the stored numbers', async () => {
    show();
    await userEvent.click(screen.getByRole('button', {name: 'Edit referral settings'}));
    const dialog = within(screen.getByRole('dialog', {name: 'Referral settings'}));
    expect(dialog.getByLabelText('Friend points')).toHaveValue(400);
  });

  it('opens an empty package form from its card', async () => {
    show();
    await userEvent.click(screen.getByRole('button', {name: 'Create package draft'}));
    const dialog = within(screen.getByRole('dialog', {name: 'New service package'}));
    for (const label of ['Name', 'Services', 'Visits', 'Total price (₹)']) expect(dialog.getByLabelText(label)).toHaveValue(label === 'Name' || label === 'Services' ? '' : null);
  });

  it('gives no write control to a reader', () => {
    show(false);
    expect(screen.queryByRole('button', {name: /draft|referral settings|Edit|Delete/})).toBeNull();
  });

  it('says so when there is no draft', () => {
    show(true, [], null);
    expect(screen.getByRole('heading', {name: 'No drafts yet.'})).toBeInTheDocument();
    expect(screen.getByText('Referrer points').nextElementSibling).toHaveTextContent('Not set');
  });
});
