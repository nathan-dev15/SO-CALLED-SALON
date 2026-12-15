import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {signIn} from '../lib/actions';
import {LoginForm} from './login-form';

vi.mock('../lib/actions', () => ({signIn: vi.fn()}));

const FAILED = 'Sign in failed.';

async function attempt(password: string) {
  // clear() first: user-event keeps its own copy of a value across a native form reset.
  await userEvent.clear(screen.getByLabelText('Password'));
  await userEvent.type(screen.getByLabelText('Password'), password);
  await userEvent.click(screen.getByRole('button', {name: 'Sign in'}));
}

describe('sign-in form', () => {
  it.each(['CUSTOMER', 'TENANT_ADMIN', 'STYLIST'])('offers a forgotten-password link to %s', (role) => {
    render(<LoginForm role={role} />);
    expect(screen.getByRole('link', {name: 'Forgot password?'})).toHaveAttribute('href', '/password/forgot');
  });

  it('keeps the typed email after a failed sign-in, and clears the password', async () => {
    vi.mocked(signIn).mockResolvedValue(FAILED);
    render(<LoginForm role="CUSTOMER" />);

    await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
    await attempt('a-test-only-password');
    await screen.findByText(FAILED);

    await vi.waitFor(() => expect(screen.getByLabelText('Password')).toHaveValue(''));
    expect(screen.getByLabelText('Email')).toHaveValue('typed@example.test');
  });

  it('sends the same email again on a retry that only retypes the password', async () => {
    vi.mocked(signIn).mockResolvedValue(FAILED);
    render(<LoginForm role="CUSTOMER" />);

    await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
    await attempt('a-test-only-password');
    await screen.findByText(FAILED);
    await vi.waitFor(() => expect(screen.getByLabelText('Password')).toHaveValue(''));
    await attempt('a-second-test-password');

    await vi.waitFor(() => expect(signIn).toHaveBeenCalledTimes(2));
    const form = vi.mocked(signIn).mock.lastCall![3];
    expect(Object.fromEntries(form)).toEqual({email: 'typed@example.test', password: 'a-second-test-password'});
  });
});
