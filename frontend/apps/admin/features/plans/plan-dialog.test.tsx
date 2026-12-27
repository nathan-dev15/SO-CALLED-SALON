import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, describe, expect, it, vi} from 'vitest';
import {savePlan} from './actions';
import {PlanDialog} from './plan-dialog';

vi.mock('./actions', () => ({savePlan: vi.fn()}));

beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) { this.setAttribute('open', ''); };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

async function fill() {
  render(<PlanDialog label="Add plan" />);
  await userEvent.click(screen.getByRole('button', {name: 'Add plan'}));
  await userEvent.type(screen.getByLabelText('Name'), 'Pro');
  await userEvent.type(screen.getByLabelText(/Total price/), '1499');
  return screen.getAllByRole('button', {name: 'Add plan'})[1]!;
}

describe('plan pop-up', () => {
  it('cannot add the same plan again after it was saved', async () => {
    vi.mocked(savePlan).mockReset().mockResolvedValue({ok: true, message: 'Plan added.'});
    const add = await fill();
    await userEvent.click(add);
    await screen.findByText('Plan added.');
    expect(add).toBeDisabled();
  });

  // Last: React holds every later action behind one that never answers.
  it('sends one request however often Save is clicked', async () => {
    vi.mocked(savePlan).mockReset().mockImplementation(() => new Promise<never>(() => {}));
    const add = await fill();
    for (let i = 0; i < 3; i++) await userEvent.click(add);
    expect(add).toBeDisabled();
    expect(savePlan).toHaveBeenCalledTimes(1);
  });
});
