import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {ConfirmAction, type ActionResult, type ConfirmMutation} from './confirm';

const replies = (message: string, ok = true) => vi.fn<ConfirmMutation>(async () => ({ok, message}));
const props = (action: ConfirmMutation) => ({
  label: 'Withdraw approval',
  question: 'Withdraw approval of Lotus Salon? The public will no longer see this salon.',
  confirmLabel: 'Yes, withdraw',
  formLabel: 'Confirm withdrawal for Lotus Salon',
  action,
});
const ask = () => userEvent.click(screen.getByRole('button', {name: 'Withdraw approval'}));

describe('ConfirmAction', () => {
  it('does nothing on the first click: it asks', async () => {
    const action = replies('Approval withdrawn.');
    render(<ConfirmAction {...props(action)} />);

    await ask();

    expect(screen.getByRole('form', {name: 'Confirm withdrawal for Lotus Salon'})).toBeInTheDocument();
    expect(screen.getByText(/The public will no longer see this salon/)).toBeInTheDocument();
    expect(action).not.toHaveBeenCalled();
  });

  it('runs the action on the second click and shows what the server said', async () => {
    const action = replies('Approval withdrawn.');
    render(<ConfirmAction {...props(action)} />);

    await ask();
    await userEvent.click(screen.getByRole('button', {name: 'Yes, withdraw'}));

    expect(await screen.findByText('Approval withdrawn.')).toBeInTheDocument();
    expect(action).toHaveBeenCalledTimes(1);
  });

  it('announces the reply, so it is not seen only by the eye', async () => {
    render(<ConfirmAction {...props(replies('Request rejected by backend.', false))} />);

    await ask();
    await userEvent.click(screen.getByRole('button', {name: 'Yes, withdraw'}));

    expect(await screen.findByRole('status')).toHaveTextContent('Request rejected by backend.');
  });

  it('takes focus to Cancel, and gives it back to the button that asked', async () => {
    render(<ConfirmAction {...props(replies('Approval withdrawn.'))} />);

    await ask();
    await waitFor(() => expect(screen.getByRole('button', {name: 'Cancel'})).toHaveFocus());
    await userEvent.click(screen.getByRole('button', {name: 'Cancel'}));

    await waitFor(() => expect(screen.getByRole('button', {name: 'Withdraw approval'})).toHaveFocus());
  });

  it('leaves the record alone when the question is cancelled', async () => {
    const action = replies('Approval withdrawn.');
    render(<ConfirmAction {...props(action)} />);

    await ask();
    await userEvent.click(screen.getByRole('button', {name: 'Cancel'}));

    expect(action).not.toHaveBeenCalled();
    expect(screen.queryByRole('form')).toBeNull();
  });

  it('disables the button while the action runs', async () => {
    let finish: (result: ActionResult) => void = () => {};
    const action: ConfirmMutation = () => new Promise((resolve) => (finish = resolve));
    render(<ConfirmAction {...props(action)} />);

    await ask();
    await userEvent.click(screen.getByRole('button', {name: 'Yes, withdraw'}));

    expect(await screen.findByRole('button', {name: 'Working…'})).toBeDisabled();
    finish({ok: true, message: 'Approval withdrawn.'});
    expect(await screen.findByText('Approval withdrawn.')).toBeInTheDocument();
  });

  it('writes no inline style', async () => {
    const {container} = render(<ConfirmAction {...props(replies('Done.'))} />);
    await ask();
    expect(container.querySelector('[style]')).toBeNull();
  });
});
