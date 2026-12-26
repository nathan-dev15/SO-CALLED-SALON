import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {changePassword, saveProfile, setPicture} from './actions';
import {AccountSettings} from './account';

vi.mock('next/navigation', () => ({useRouter: () => ({refresh: vi.fn()})}));
vi.mock('./actions', () => ({changePassword: vi.fn(), saveProfile: vi.fn(), setPicture: vi.fn()}));
vi.mock('../uploads/actions', () => ({presignUpload: vi.fn(), completeUpload: vi.fn()}));

const account = {email: 'ada@example.test', name: 'Ada', phone: '98400', picture_upload_id: 'pic1'};

describe('account settings', () => {
  beforeEach(() => {
    vi.mocked(saveProfile).mockResolvedValue({ok: true, message: 'Profile saved.'});
    vi.mocked(changePassword).mockResolvedValue({ok: false, message: 'The current password or the code is not correct.'});
    vi.mocked(setPicture).mockResolvedValue({ok: true, message: 'Picture removed.'});
  });

  it('shows the email, picture and stored profile, and saves the profile', async () => {
    render(<AccountSettings account={account} />);
    expect(screen.getByLabelText('Sign-in email')).toHaveValue('ada@example.test');
    expect(screen.getByRole('img', {name: 'Your profile picture'})).toHaveAttribute('src', '/public/uploads/pic1');
    const form = within(screen.getByRole('form', {name: 'Edit profile'}));
    await userEvent.click(form.getByRole('button', {name: 'Save profile'}));
    expect(await form.findByText('Profile saved.')).toBeInTheDocument();
  });

  it('keeps what was typed when the password change is refused', async () => {
    render(<AccountSettings account={account} />);
    const form = within(screen.getByRole('form', {name: 'Change password'}));
    for (const [label, text] of [['Current password', 'old passphrase 1'], ['New password', 'new passphrase 2'], ['New password again', 'new passphrase 2'], ['Authenticator code', '123456']] as const)
      await userEvent.type(form.getByLabelText(label), text);
    await userEvent.click(form.getByRole('button', {name: 'Change password'}));
    expect(await form.findByText('The current password or the code is not correct.')).toBeInTheDocument();
    expect(form.getByLabelText('Current password')).toHaveValue('old passphrase 1');
  });

  it('removes the picture', async () => {
    render(<AccountSettings account={account} />);
    await userEvent.click(screen.getByRole('button', {name: 'Remove picture'}));
    expect(setPicture).toHaveBeenCalledWith(null);
  });

  it('removes the picture once however often it is clicked', async () => {
    vi.mocked(setPicture).mockClear().mockImplementation(() => new Promise<never>(() => {}));
    render(<AccountSettings account={account} />);
    const remove = screen.getByRole('button', {name: 'Remove picture'});
    for (let i = 0; i < 3; i++) await userEvent.click(remove);
    expect(remove).toBeDisabled();
    expect(setPicture).toHaveBeenCalledTimes(1);
  });

  it('ticks each password rule as it is met, and can show the passwords', async () => {
    render(<AccountSettings account={account} />);
    const rules = within(screen.getByRole('list', {name: 'Password rules'}));
    expect(rules.getAllByText('(not yet)')).toHaveLength(2);
    await userEvent.type(screen.getByLabelText('New password'), 'new passphrase 2');
    await userEvent.type(screen.getByLabelText('New password again'), 'new passphrase 2');
    expect(rules.getAllByText('(done)')).toHaveLength(2);
    await userEvent.click(screen.getByLabelText('Show passwords'));
    expect(screen.getByLabelText('New password')).toHaveAttribute('type', 'text');
  });

  it('shows initials when there is no picture', () => {
    render(<AccountSettings account={{...account, name: 'Ada Lovelace', picture_upload_id: null}} />);
    expect(screen.getByText('AL')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });
});
