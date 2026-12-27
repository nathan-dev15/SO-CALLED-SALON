import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, describe, expect, it, vi} from 'vitest';
import {SettingsMissing, SettingsRules} from './rules';

// jsdom knows <dialog> but implements none of its behaviour.
beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) { this.setAttribute('open', ''); };
  dialog.close = function close(this: HTMLDialogElement) { this.removeAttribute('open'); };
});

const row = {id: 'platform', values: {booking_hold_minutes: 15, max_sessions: 5, updated_at: '2026-12-20T10:00:00Z'}};
const open = async (name: string) => userEvent.click(screen.getByRole('button', {name: `Edit ${name}`}));

describe('platform rules', () => {
  it('shows each rule with its value, and online payments with no Edit button', () => {
    render(<SettingsRules row={row} canWrite action={vi.fn(async () => 'Saved.')} />);
    expect(screen.getByText('15 minutes')).toBeInTheDocument();
    expect(screen.getByText('5 devices')).toBeInTheDocument();
    expect(screen.getByText('Disabled')).toBeInTheDocument();
    expect(screen.getAllByRole('button', {name: /^Edit /})).toHaveLength(2);
    expect(screen.getByText(/Last changed/)).toBeInTheDocument();
  });

  it('offers no Edit button without the write permission', () => {
    render(<SettingsRules row={row} canWrite={false} action={vi.fn(async () => 'Saved.')} />);
    expect(screen.queryByRole('button', {name: /^Edit /})).not.toBeInTheDocument();
  });

  it('saves the typed value and sends the other one unchanged', async () => {
    const action = vi.fn(async (_previous: string, _form: FormData) => 'Saved.');
    render(<SettingsRules row={row} canWrite action={action} />);
    await open('Booking hold');
    const hold = screen.getByLabelText('Booking hold (minutes)');
    expect(hold).toHaveAttribute('max', '60');
    await userEvent.clear(hold);
    await userEvent.type(hold, '20');
    await userEvent.click(screen.getByRole('button', {name: 'Save'}));
    await vi.waitFor(() => expect(action).toHaveBeenCalled());
    expect(Object.fromEntries(action.mock.lastCall![1])).toEqual({booking_hold_minutes: '20', max_sessions: '5'});
  });

  it('names the missing-row state as a database fix, not an empty list', () => {
    render(<SettingsMissing />);
    expect(screen.getByRole('alert')).toHaveTextContent(/not been initialised/);
  });

  // Last: React holds every later action behind one that never answers.
  it('saves once however often the button is clicked', async () => {
    const action = vi.fn((_previous: string, _form: FormData) => new Promise<string>(() => {}));
    render(<SettingsRules row={row} canWrite action={action} />);
    await open('Maximum sessions per account');
    const button = screen.getByRole('button', {name: 'Save'});
    for (let i = 0; i < 3; i++) await userEvent.click(button);
    expect(button).toBeDisabled();
    expect(action).toHaveBeenCalledTimes(1);
  });
});
