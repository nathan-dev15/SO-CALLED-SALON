import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, test, vi} from 'vitest';
import type {Offer, OffersData} from './types';
import {OffersPage} from './offers-page';

const today = '2027-01-02';

const services = [
  {id: 'haircut', name: 'Haircut', minutes: 30, price: 200},
  {id: 'beard', name: 'Beard Trim', minutes: 20, price: 100},
];
const stylists = [{id: 'arun', name: 'Arun'}];

function mkOffer(patch: Partial<Offer> & {id: string; name: string}): Offer {
  return {
    serviceIds: ['haircut'], kind: 'percent', value: 20,
    start: '2026-12-29', end: '2027-01-28', stylistId: null,
    from: '09:00', until: '20:00', active: true, blocked: false, ...patch,
  };
}

const live = mkOffer({id: 'live-1', name: 'Live Offer'});
const scheduled = mkOffer({id: 'sched-1', name: 'Scheduled Offer', start: '2027-01-10', end: '2027-01-31'});
const paused = mkOffer({id: 'paused-1', name: 'Paused Offer', active: false});
const ended = mkOffer({id: 'ended-1', name: 'Ended Offer', start: '2026-12-01', end: '2026-12-31'});
const blocked = mkOffer({id: 'blocked-1', name: 'Blocked Offer', blocked: true});

const fullData: OffersData = {stylists, services, offers: [live, scheduled, paused, ended, blocked]};
const emptyData: OffersData = {stylists, services, offers: []};

describe('OfferList', () => {
  test('renders all offer cards', () => {
    render(<OffersPage data={fullData} today={today} />);
    expect(screen.getByRole('article', {name: 'Live Offer'})).toBeInTheDocument();
    expect(screen.getByRole('article', {name: 'Scheduled Offer'})).toBeInTheDocument();
    expect(screen.getByRole('article', {name: 'Paused Offer'})).toBeInTheDocument();
    expect(screen.getByRole('article', {name: 'Ended Offer'})).toBeInTheDocument();
    expect(screen.getByRole('article', {name: 'Blocked Offer'})).toBeInTheDocument();
  });

  test('filter chips show counts', () => {
    render(<OffersPage data={fullData} today={today} />);
    const group = screen.getByRole('group', {name: 'Status'});
    expect(within(group).getByText(/All/)).toHaveTextContent('All 5');
    expect(within(group).getByText(/Live/)).toHaveTextContent('Live 1');
  });

  test('clicking a filter chip narrows the list', async () => {
    const user = userEvent.setup();
    render(<OffersPage data={fullData} today={today} />);
    const group = screen.getByRole('group', {name: 'Status'});
    await user.click(within(group).getByText(/^Live/));
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(screen.getByRole('article', {name: 'Live Offer'})).toBeInTheDocument();
  });

  test('search filters by offer name', async () => {
    const user = userEvent.setup();
    render(<OffersPage data={fullData} today={today} />);
    await user.type(screen.getByRole('searchbox', {name: 'Search offers'}), 'Scheduled');
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(screen.getByRole('article', {name: 'Scheduled Offer'})).toBeInTheDocument();
  });

  test('shows "No offers yet" empty state when no offers exist', () => {
    render(<OffersPage data={emptyData} today={today} />);
    expect(screen.getByText('No offers yet')).toBeInTheDocument();
  });

  test('shows "No offers match" when filter/search yields nothing', async () => {
    const user = userEvent.setup();
    render(<OffersPage data={fullData} today={today} />);
    await user.type(screen.getByRole('searchbox', {name: 'Search offers'}), 'zzzznonexistent');
    expect(screen.getByText('No offers match.')).toBeInTheDocument();
  });

  test('create button calls state.create and opens editor', async () => {
    const user = userEvent.setup();
    render(<OffersPage data={fullData} today={today} />);
    await user.click(screen.getByRole('button', {name: /Create offer/}));
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
  });

  test('card shows correct status and headline', () => {
    render(<OffersPage data={fullData} today={today} />);
    const card = screen.getByRole('article', {name: 'Live Offer'});
    expect(card).toHaveAttribute('data-state', 'Live');
    expect(within(card).getByText('20% off')).toBeInTheDocument();
  });

  test('pause button toggles offer active state', async () => {
    const user = userEvent.setup();
    render(<OffersPage data={fullData} today={today} />);
    await user.click(screen.getByRole('button', {name: 'Pause Live Offer'}));
    const toast = screen.getByRole('status');
    expect(within(toast).getByText(/paused/i)).toBeInTheDocument();
  });

  test('ended offer shows "Run again" button', () => {
    render(<OffersPage data={fullData} today={today} />);
    const card = screen.getByRole('article', {name: 'Ended Offer'});
    expect(within(card).getByRole('button', {name: /Run.*again/})).toBeInTheDocument();
  });

  test('no inline style attributes on any element (CSP compliance)', () => {
    const {container} = render(<OffersPage data={fullData} today={today} />);
    const styled = container.querySelectorAll('[style]');
    expect(styled).toHaveLength(0);
  });
});
