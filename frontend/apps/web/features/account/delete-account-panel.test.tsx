import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {DeleteAccountPanel} from './delete-account-panel';
import {deleteOwnAccount} from './delete-account';
import {SuspendedBanner} from './suspended-banner';

vi.mock('./delete-account', () => ({deleteOwnAccount: vi.fn()}));

beforeEach(() => {
  // jsdom has no modal dialogs: model showModal and close with the open attribute.
  HTMLDialogElement.prototype.showModal = function showModal() {
    this.setAttribute('open', '');
  };
  HTMLDialogElement.prototype.close = function close() {
    this.removeAttribute('open');
  };
});

describe('account deletion panel', () => {
  it.each([
    ['CUSTOMER', /upcoming bookings are cancelled/],
    ['TENANT_ADMIN', /salon is closed/],
    ['STYLIST', /leave this salon/],
  ] as const)('tells a %s what closing the account does', (kind, text) => {
    render(<DeleteAccountPanel kind={kind} />);
    expect(screen.getAllByText(text).length).toBeGreaterThan(0);
  });

  it('asks before deleting: the dialog opens, and keeping the account closes it without a call', async () => {
    render(<DeleteAccountPanel kind="CUSTOMER" />);
    await userEvent.click(screen.getByRole('button', {name: 'Close my account…'}));
    expect(screen.getByRole('dialog')).toBeVisible();
    await userEvent.click(screen.getByRole('button', {name: 'Keep my account'}));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(deleteOwnAccount).not.toHaveBeenCalled();
  });

  it('submits only once the confirmation word is typed, and shows a refusal', async () => {
    vi.mocked(deleteOwnAccount).mockResolvedValue({status: 'error', message: 'Service unavailable. Nothing was changed.'});
    render(<DeleteAccountPanel kind="STYLIST" />);
    await userEvent.click(screen.getByRole('button', {name: 'Close my account…'}));
    const field = screen.getByLabelText(/Type DELETE/);
    await userEvent.click(screen.getByRole('button', {name: 'Close my account'}));
    expect(deleteOwnAccount).not.toHaveBeenCalled(); // required + pattern block an empty form
    await userEvent.type(field, 'DELETE');
    await userEvent.click(screen.getByRole('button', {name: 'Close my account'}));
    expect(deleteOwnAccount).not.toHaveBeenCalled(); // the password is required too
    await userEvent.type(screen.getByLabelText('Your password'), 'correct horse battery');
    await userEvent.click(screen.getByRole('button', {name: 'Close my account'}));
    expect(deleteOwnAccount).toHaveBeenCalledOnce();
    expect(await screen.findByText('Service unavailable. Nothing was changed.')).toBeInTheDocument();
  });
});

describe('suspended salon banner', () => {
  it('announces the suspension', () => {
    render(<SuspendedBanner />);
    expect(screen.getByRole('alert')).toHaveTextContent('This salon is suspended.');
  });

  it.each([
    ['by default', {}],
    ['for an owner', {audience: 'owner'}],
  ] as const)('keeps the owner wording %s', (_label, props) => {
    render(<SuspendedBanner {...props} />);
    expect(screen.getByRole('alert')).toHaveTextContent(
      'This salon is suspended. It is hidden from customers and cannot be booked until the platform team reinstates it. Contact support if you did not expect this.',
    );
  });

  it('tells a stylist that bookings are paused and to contact the salon owner', () => {
    render(<SuspendedBanner audience="stylist" />);
    const banner = screen.getByRole('alert');
    expect(banner).toHaveTextContent('This salon is suspended. Bookings are paused.');
    expect(banner).toHaveTextContent('Please contact the salon owner for details.');
    // Nothing a stylist cannot act on: support and the platform team are the owner's to contact.
    expect(banner).not.toHaveTextContent(/support|platform team/i);
  });

  it.each(['owner', 'stylist'] as const)('uses no inline style for %s, which the production CSP would block', audience => {
    render(<SuspendedBanner audience={audience} />);
    const banner = screen.getByRole('alert');
    expect(banner).not.toHaveAttribute('style');
    expect(banner.querySelector('[style]')).toBeNull();
  });
});
