import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {resendVerification} from '../lib/account-actions';
import {ResendVerificationForm} from './resend-verification-form';

vi.mock('../lib/account-actions', () => ({resendVerification: vi.fn()}));

const send = async () => {
  await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
  await userEvent.click(screen.getByRole('button', {name: 'Send verification email'}));
};

describe('resend verification form', () => {
  it('answers without saying whether the address has an account', async () => {
    vi.mocked(resendVerification).mockResolvedValue({status: 'done', message: ''});
    render(<ResendVerificationForm />);
    await send();
    expect(await screen.findByRole('status')).toHaveTextContent('If that address has an account');
  });

  it('keeps the typed email when the limit is reached', async () => {
    vi.mocked(resendVerification).mockResolvedValue({status: 'error', message: 'Too many attempts. Wait a few minutes and try again.'});
    render(<ResendVerificationForm />);
    await send();
    await screen.findByText(/Too many attempts/);
    expect(screen.getByLabelText('Email')).toHaveValue('typed@example.test');
  });
});
