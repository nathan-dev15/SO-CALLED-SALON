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
});
