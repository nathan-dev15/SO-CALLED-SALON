import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {SettingsForm, SettingsMissing} from './settings-form';

const row = {id: 'platform', values: {booking_hold_minutes: 15, max_sessions: 5, updated_at: '2026-12-20T10:00:00Z'}};

describe('settings form', () => {
  it('shows the two described fields with their ranges and current values', () => {
    render(<SettingsForm row={row} action={vi.fn(async () => 'Saved.')} />);
    const hold = screen.getByLabelText('Booking hold (minutes)');
    expect(hold).toHaveValue(15);
    expect(hold).toHaveAttribute('min', '1');
    expect(hold).toHaveAttribute('max', '60');
    const sessions = screen.getByLabelText('Maximum sessions per account');
    expect(sessions).toHaveValue(5);
    expect(sessions).toHaveAttribute('max', '20');
    expect(screen.getByText(/Last changed/)).toBeInTheDocument();
  });

  it('saves the typed values through the bound action', async () => {
    const action = vi.fn(async (_previous: string, _form: FormData) => 'Saved.');
    render(<SettingsForm row={row} action={action} />);
    await userEvent.clear(screen.getByLabelText('Booking hold (minutes)'));
    await userEvent.type(screen.getByLabelText('Booking hold (minutes)'), '20');
    await userEvent.click(screen.getByRole('button', {name: 'Save settings'}));
    await vi.waitFor(() => expect(action).toHaveBeenCalled());
    expect(Object.fromEntries(action.mock.lastCall![1])).toMatchObject({booking_hold_minutes: '20', max_sessions: '5'});
  });

  it('names the missing-row state as a database fix, not an empty list', () => {
    render(<SettingsMissing />);
    expect(screen.getByRole('alert')).toHaveTextContent(/not been initialised/);
  });

  // Last: React holds every later action behind one that never answers.
  it('saves once however often the button is clicked', async () => {
    const action = vi.fn((_previous: string, _form: FormData) => new Promise<string>(() => {}));
    render(<SettingsForm row={row} action={action} />);
    const button = screen.getByRole('button', {name: 'Save settings'});
    for (let i = 0; i < 3; i++) await userEvent.click(button);
    expect(button).toBeDisabled();
    expect(action).toHaveBeenCalledTimes(1);
  });
});
