import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {StrictMode} from 'react';
import {describe, expect, it, vi} from 'vitest';
import {setNewPassword} from '../lib/account-actions';
import {NewPasswordForm} from './new-password-form';

vi.mock('../lib/account-actions', () => ({setNewPassword: vi.fn()}));

const TOKEN = 'T'.repeat(43);
const PASSWORD = 'a-test-only-password';

const open = (hash: string, kind: 'reset' | 'invitation' = 'reset', customerSignIn = false) => {
  window.history.replaceState(null, '', `/password/reset${hash}`);
  // Strict mode runs effects twice, as `next dev` does; the token must survive that.
  return render(<StrictMode><NewPasswordForm kind={kind} customerSignIn={customerSignIn} /></StrictMode>);
};
const submit = async () => {
  await userEvent.type(await screen.findByLabelText('New password'), PASSWORD);
  await userEvent.type(screen.getByLabelText('Repeat password'), PASSWORD);
  await userEvent.click(screen.getByRole('button', {name: 'Set password'}));
};

describe('new password form', () => {
  it('takes the token out of the address bar, never shows it and sends nothing before submit', async () => {
    const {container} = open(`#token=${TOKEN}`);
    await screen.findByLabelText('New password');
    expect(window.location.hash).toBe('');
    expect(window.location.pathname).toBe('/password/reset');
    expect(container.innerHTML).not.toContain(TOKEN);
    expect(setNewPassword).not.toHaveBeenCalled();
  });

  it('sends the token with the password on submit, and links to sign-in when done', async () => {
    vi.mocked(setNewPassword).mockResolvedValue({status: 'done', message: ''});
    open(`#token=${TOKEN}`, 'invitation');
    await submit();

    // A longer wait than the 1 s default, which a loaded machine can exceed.
    expect(await screen.findByText(/Your password is set/, {}, {timeout: 10_000})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Salon owner sign in'})).toHaveAttribute('href', '/partner/login');
    expect(screen.getByRole('link', {name: 'Stylist sign in'})).toHaveAttribute('href', '/stylist/login');
    const [kind, , form] = vi.mocked(setNewPassword).mock.lastCall!;
    expect(kind).toBe('invitation');
    expect(Object.fromEntries(form)).toEqual({token: TOKEN, password: PASSWORD, confirm: PASSWORD});
  });

  it.each([
    [true, 'links a customer to /login after a reset while customer sign-in exists'],
    [false, 'leaves the customer link out when customer sign-in is hidden'],
  ])('%s: %s', async (customerSignIn) => {
    vi.mocked(setNewPassword).mockResolvedValue({status: 'done', message: ''});
    open(`#token=${TOKEN}`, 'reset', customerSignIn);
    await submit();
    expect(await screen.findByText(/Your password is set/, {}, {timeout: 10_000})).toBeInTheDocument();
    const link = screen.queryByRole('link', {name: 'Customer sign in'});
    if (customerSignIn) expect(link).toHaveAttribute('href', '/login');
    else expect(link).not.toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Salon owner sign in'})).toBeInTheDocument();
  });

  it('keeps the form and shows the message when the save fails', async () => {
    vi.mocked(setNewPassword).mockResolvedValue({status: 'error', message: 'The passwords do not match.'});
    open(`#token=${TOKEN}`);
    await submit();
    expect(await screen.findByText('The passwords do not match.')).toBeInTheDocument();
    expect(screen.getByLabelText('New password')).toBeInTheDocument();
  });

  it.each([
    ['there is no fragment', ''],
    ['the fragment has no token', '#other=1'],
    ['the token is malformed', '#token=short'],
  ])('reports an invalid link when %s', async (_label, hash) => {
    open(hash);
    expect(await screen.findByRole('alert')).toHaveTextContent('invalid or has expired');
    expect(window.location.hash).toBe('');
    expect(screen.queryByLabelText('New password')).not.toBeInTheDocument();
    expect(setNewPassword).not.toHaveBeenCalled();
  });

  it.each([
    ['reset', 'Request a new link'],
    ['invitation', 'send a new invitation'],
  ] as const)('says what to do about a refused %s link', async (kind, advice) => {
    vi.mocked(setNewPassword).mockResolvedValue({status: 'invalid_link', message: ''});
    open(`#token=${TOKEN}`, kind);
    await submit();
    expect(await screen.findByText(/invalid or has expired/)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(advice);
  });
});
