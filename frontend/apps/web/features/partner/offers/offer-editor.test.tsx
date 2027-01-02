import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, test} from 'vitest';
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
const ended = mkOffer({id: 'ended-1', name: 'Ended Offer', start: '2026-12-01', end: '2026-12-31'});

const data: OffersData = {stylists, services, offers: [live, ended]};

async function openEditor() {
  const user = userEvent.setup();
  render(<OffersPage data={data} today={today} />);
  await user.click(screen.getByRole('button', {name: /Create offer/}));
  return user;
}

describe('OfferEditor', () => {
  test('renders step 1 (services) on create', async () => {
    await openEditor();
    expect(screen.getByText('What is on offer?')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', {name: /Haircut/})).toBeInTheDocument();
  });

  test('selecting a service updates the draft', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    expect(screen.getByText(/1 service/)).toBeInTheDocument();
  });

  test('next button advances to step 2 when services selected', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    expect(screen.getByText('How much do customers save?')).toBeInTheDocument();
  });

  test('next button shows error when no services selected', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    expect(screen.getByRole('alert')).toHaveTextContent('Choose at least one service');
  });

  test('discount type buttons switch kind', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    const typeGroup = screen.getByRole('group', {name: 'Discount type'});
    await user.click(within(typeGroup).getByText('Amount off'));
    expect(within(typeGroup).getByText('Amount off')).toHaveAttribute('aria-pressed', 'true');
  });

  test('entering a value updates the draft', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    const input = screen.getByLabelText('Percentage off');
    await user.type(input, '20');
    expect(screen.getAllByText(/Customer pays/).length).toBeGreaterThan(0);
  });

  test('step 3 shows date inputs and stylist chips', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    await user.click(screen.getByRole('button', {name: '20%'}));
    await user.click(screen.getByRole('button', {name: /Next: when/i}));
    expect(screen.getByText('When can customers use it?')).toBeInTheDocument();
    expect(screen.getByRole('group', {name: 'Stylist'})).toBeInTheDocument();
  });

  test('step 4 shows name input and recap', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    await user.click(screen.getByRole('button', {name: '20%'}));
    await user.click(screen.getByRole('button', {name: /Next: when/i}));
    await user.click(screen.getByRole('button', {name: /Next: name/i}));
    expect(screen.getByText('Name it and check')).toBeInTheDocument();
    expect(screen.getByLabelText('Offer name')).toBeInTheDocument();
  });

  test('save button publishes the offer and closes editor', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    await user.click(screen.getByRole('button', {name: '20%'}));
    await user.click(screen.getByRole('button', {name: /Next: when/i}));
    await user.click(screen.getByRole('button', {name: /Next: name/i}));
    await user.type(screen.getByLabelText('Offer name'), 'Test Offer');
    await user.click(screen.getByRole('button', {name: /Publish offer/}));
    expect(screen.queryByText('Name it and check')).not.toBeInTheDocument();
    expect(screen.getByRole('article', {name: 'Test Offer'})).toBeInTheDocument();
  });

  test('save paused button saves with active=false', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    await user.click(screen.getByRole('button', {name: '20%'}));
    await user.click(screen.getByRole('button', {name: /Next: when/i}));
    await user.click(screen.getByRole('button', {name: /Next: name/i}));
    await user.type(screen.getByLabelText('Offer name'), 'Paused One');
    await user.click(screen.getByRole('button', {name: 'Save paused'}));
    expect(screen.queryByText('Name it and check')).not.toBeInTheDocument();
  });

  test('cancel on clean draft closes editor', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('button', {name: 'Cancel'}));
    expect(screen.queryByText('What is on offer?')).not.toBeInTheDocument();
  });

  test('cancel on dirty draft shows confirmation', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Close/}));
    expect(screen.getByText('Leave without saving this offer?')).toBeInTheDocument();
  });

  test('discard confirmation closes editor', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Close/}));
    await user.click(screen.getByRole('button', {name: 'Discard'}));
    expect(screen.queryByText('What is on offer?')).not.toBeInTheDocument();
  });

  test('customer preview shows price breakdown', async () => {
    const user = await openEditor();
    await user.click(screen.getByRole('checkbox', {name: /Haircut/}));
    await user.click(screen.getByRole('button', {name: /Next: discount/i}));
    await user.click(screen.getByRole('button', {name: '20%'}));
    await user.click(screen.getByRole('button', {name: /Next: when/i}));
    await user.click(screen.getByRole('button', {name: /Next: name/i}));
    const preview = screen.getByLabelText('Customer preview');
    expect(within(preview).getByText('Pay at salon')).toBeInTheDocument();
    expect(within(preview).getByText('Haircut')).toBeInTheDocument();
  });
});
