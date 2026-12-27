import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {signIn} from '../lib/actions';
import {LoginForm} from './login-form';

vi.mock('../lib/actions', () => ({signIn: vi.fn()}));

const FAILED = {message: 'Sign in failed.'};

async function attempt(password: string) {
  // clear() first: user-event keeps its own copy of a value across a native form reset.
  await userEvent.clear(screen.getByLabelText('Password'));
  await userEvent.type(screen.getByLabelText('Password'), password);
  await userEvent.click(screen.getByRole('button', {name: 'Continue to security code'}));
  await userEvent.type(screen.getByLabelText('Authenticator code'), '123456');
  await userEvent.click(screen.getByRole('button', {name: 'Sign in'}));
}

describe('sign-in form', () => {
  it('asks for the code on a second step, and sends nothing before it', async () => {
    vi.mocked(signIn).mockClear();
    render(<LoginForm role="SUPER_ADMIN" entry="private-entry" />);
    expect(screen.queryByLabelText('Authenticator code')).toBeNull();

    await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
    await userEvent.type(screen.getByLabelText('Password'), 'a-test-only-password');
    await userEvent.click(screen.getByRole('button', {name: 'Continue to security code'}));

    expect(screen.getByRole('heading', {name: 'Multi-factor verification'})).toBeVisible();
    expect(signIn).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', {name: 'Change email or password'}));
    expect(screen.getByLabelText('Email')).toHaveValue('typed@example.test');
  });

  it('shows and hides the password', async () => {
    render(<LoginForm role="SUPER_ADMIN" entry="private-entry" />);
    await userEvent.click(screen.getByRole('button', {name: 'Show password'}));
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'text');
    await userEvent.click(screen.getByRole('button', {name: 'Hide password'}));
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password');
  });

  it('keeps the typed email after a failed sign-in, and clears the password', async () => {
    vi.mocked(signIn).mockResolvedValue(FAILED);
    render(<LoginForm role="SUPER_ADMIN" entry="private-entry" />);

    await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
    await attempt('a-test-only-password');
    await screen.findByText(FAILED.message);

    await vi.waitFor(() => expect(screen.getByLabelText('Password')).toHaveValue(''));
    expect(screen.getByLabelText('Email')).toHaveValue('typed@example.test');
  });

  it('sends the same email again on a retry that only retypes the password', async () => {
    vi.mocked(signIn).mockResolvedValue(FAILED);
    render(<LoginForm role="SUPER_ADMIN" entry="private-entry" />);

    await userEvent.type(screen.getByLabelText('Email'), 'typed@example.test');
    await attempt('a-test-only-password');
    await screen.findByText(FAILED.message);
    await vi.waitFor(() => expect(screen.getByLabelText('Password')).toHaveValue(''));
    await attempt('a-second-test-password');

    await vi.waitFor(() => expect(signIn).toHaveBeenCalledTimes(2));
    const form = vi.mocked(signIn).mock.lastCall![3];
    expect(Object.fromEntries(form)).toEqual({email: 'typed@example.test', password: 'a-second-test-password', otp: '123456'});
  });
});
