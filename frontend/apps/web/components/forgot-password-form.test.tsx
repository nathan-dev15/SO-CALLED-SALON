import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {requestPasswordReset} from '../lib/account-actions';
import {ForgotPasswordForm} from './forgot-password-form';

vi.mock('../lib/account-actions', () => ({requestPasswordReset: vi.fn()}));

const send = async () => {
  await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
  await userEvent.click(screen.getByRole('button', {name: 'Send reset link'}));
};

describe('forgot password form', () => {
  it('answers without saying whether the address has an account', async () => {
    vi.mocked(requestPasswordReset).mockResolvedValue({status: 'done', message: ''});
    render(<ForgotPasswordForm />);
    await send();
    expect(await screen.findByRole('status')).toHaveTextContent('If an account exists for that address');
  });

  it('keeps the typed email when the request fails', async () => {
    vi.mocked(requestPasswordReset).mockResolvedValue({status: 'error', message: 'Try again.'});
    render(<ForgotPasswordForm />);
    await send();
    await screen.findByText('Try again.');
    expect(screen.getByLabelText('Email')).toHaveValue('typed@example.test');
  });
});
