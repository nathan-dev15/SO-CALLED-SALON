import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {changeTemporaryPassword} from '../../lib/account-actions';
import {ChangeTemporaryPassword} from './change-temporary-password';

vi.mock('../../lib/account-actions', () => ({changeTemporaryPassword: vi.fn()}));
beforeEach(() => vi.mocked(changeTemporaryPassword).mockReset());

describe('set a new password at first sign-in', () => {
  it('asks for the temporary password once and the new one twice', () => {
    const {container} = render(<ChangeTemporaryPassword />);
    for (const label of ['Temporary password', 'New password', 'Repeat new password']) expect(screen.getByLabelText(label)).toHaveAttribute('type', 'password');
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('shows the refusal and keeps what was typed', async () => {
    vi.mocked(changeTemporaryPassword).mockResolvedValue({status: 'error', message: 'The temporary password is not correct.'});
    render(<ChangeTemporaryPassword />);
    for (const label of ['Temporary password', 'New password', 'Repeat new password']) await userEvent.type(screen.getByLabelText(label), 'A-long-pass-123');
    await userEvent.click(screen.getByRole('button', {name: 'Set new password'}));
    expect(await screen.findByText('The temporary password is not correct.')).toBeInTheDocument();
    expect(screen.getByLabelText('New password')).toHaveValue('A-long-pass-123');
  });
});
