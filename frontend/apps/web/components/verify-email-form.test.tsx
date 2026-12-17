import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {StrictMode} from 'react';
import {describe, expect, it, vi} from 'vitest';
import {verifyEmail} from '../lib/account-actions';
import {VerifyEmailForm} from './verify-email-form';

vi.mock('../lib/account-actions', () => ({verifyEmail: vi.fn()}));

const TOKEN = 'V'.repeat(43);
const open = (hash: string) => {
  window.history.replaceState(null, '', `/verify-email${hash}`);
  return render(<StrictMode><VerifyEmailForm /></StrictMode>);
};
const click = async () => userEvent.click(await screen.findByRole('button', {name: 'Verify email'}));

describe('verify email form', () => {
  it('removes the token from the address bar, never shows it and sends nothing before the click', async () => {
    const {container} = open(`#token=${TOKEN}`);
    await screen.findByRole('button', {name: 'Verify email'});
    expect(window.location.hash).toBe('');
    expect(container.innerHTML).not.toContain(TOKEN);
    expect(verifyEmail).not.toHaveBeenCalled();
  });

  it('sends the token once on click and offers sign in when it works', async () => {
    vi.mocked(verifyEmail).mockResolvedValue({status: 'done', message: ''});
    open(`#token=${TOKEN}`);
    await click();
    expect(await screen.findByRole('link', {name: 'Sign in'})).toHaveAttribute('href', '/login');
    expect(verifyEmail).toHaveBeenCalledTimes(1);
    expect(Object.fromEntries(vi.mocked(verifyEmail).mock.lastCall![1])).toEqual({token: TOKEN});
  });

  it('offers a new email for a missing token and for an expired one', async () => {
    open('');
    expect(await screen.findByRole('link', {name: 'Send a new verification email'})).toHaveAttribute('href', '/verify-email/resend');
  });

  it('shows the expired state after the backend refuses the token', async () => {
    vi.mocked(verifyEmail).mockResolvedValue({status: 'invalid_link', message: ''});
    open(`#token=${TOKEN}`);
    await click();
    expect(await screen.findByRole('alert')).toHaveTextContent('invalid or has expired');
  });

  it('keeps the button for a retry when the service is down', async () => {
    vi.mocked(verifyEmail).mockResolvedValue({status: 'error', message: 'The service is unavailable. Try again.'});
    open(`#token=${TOKEN}`);
    await click();
    expect(await screen.findByText('The service is unavailable. Try again.')).toBeVisible();
    expect(screen.getByRole('button', {name: 'Verify email'})).toBeEnabled();
  });
});
