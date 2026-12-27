import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {activatePolicy, deletePolicy, savePolicy} from './actions';
import {RewardsView} from './view';

vi.mock('./actions', () => ({savePolicy: vi.fn(), activatePolicy: vi.fn(), deletePolicy: vi.fn()}));

beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) { this.setAttribute('open', ''); };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

const policy = (id: string, status: string, joining_points = 250) => ({id, values: {joining_points, max_redemption: 10, point_value: '1.00', validity_days: 90, status}});
const rows = [policy('a', 'active'), policy('d', 'draft', 300), policy('r', 'retired', 100)];
const drafts = () => screen.getByRole('region', {name: 'Policy drafts'});

beforeEach(() => {
  vi.mocked(savePolicy).mockReset();
  vi.mocked(activatePolicy).mockReset();
  vi.mocked(deletePolicy).mockReset();
});

describe('reward policy page', () => {
  it('shows the active policy, the note, and only the drafts in the list', () => {
    render(<RewardsView rows={rows} canWrite />);
    expect(screen.getByRole('region', {name: 'Welcome bonus'})).toHaveTextContent('250 points');
    expect(screen.getByRole('region', {name: 'Redemption limit'})).toHaveTextContent('10 points');
    expect(screen.getByText('One grant per verified customer.')).toBeInTheDocument();
    expect(screen.getByText('Per eligible paid booking. No cash withdrawal.')).toBeInTheDocument();
    expect(screen.getByText('Existing grants keep their original policy version.')).toBeInTheDocument();
    expect(screen.getByLabelText('Joining points')).toHaveValue(250);
    expect(within(drafts()).getAllByRole('listitem')).toHaveLength(1);
    expect(drafts()).toHaveTextContent('300 joining points');
  });

  it('offers no change to an admin who may only read', () => {
    render(<RewardsView rows={rows} canWrite={false} />);
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByLabelText('Joining points')).toBeNull();
    expect(drafts()).toHaveTextContent('300 joining points');
  });

  it('asks before activating and reports the result', async () => {
    vi.mocked(activatePolicy).mockResolvedValue({ok: true, message: 'Policy activated.'});
    render(<RewardsView rows={rows} canWrite />);
    await userEvent.click(screen.getByRole('button', {name: 'Activate'}));
    expect(activatePolicy).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', {name: 'Activate draft'}));
    expect((await screen.findAllByText('Policy activated.')).length).toBeGreaterThan(0);
    expect(vi.mocked(activatePolicy).mock.calls[0]![0]).toBe('d');
  });

  it('asks before deleting', async () => {
    vi.mocked(deletePolicy).mockResolvedValue({ok: true, message: 'Draft deleted.'});
    render(<RewardsView rows={rows} canWrite />);
    await userEvent.click(screen.getByRole('button', {name: 'Delete'}));
    await userEvent.click(screen.getByRole('button', {name: 'Delete draft'}));
    expect((await screen.findAllByText('Draft deleted.')).length).toBeGreaterThan(0);
  });

  it('edits a draft in a pop-up', async () => {
    vi.mocked(savePolicy).mockResolvedValue({ok: true, message: 'Draft saved.'});
    render(<RewardsView rows={rows} canWrite />);
    await userEvent.click(screen.getByRole('button', {name: 'Edit draft 1'}));
    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByLabelText('Joining points')).toHaveValue(300);
    await userEvent.click(within(dialog).getByRole('button', {name: 'Save'}));
    await within(dialog).findByText('Draft saved.');
    expect(vi.mocked(savePolicy).mock.calls[0]![0]).toBe('d');
  });

  it('cannot save the same draft twice without a change', async () => {
    vi.mocked(savePolicy).mockResolvedValue({ok: true, message: 'Draft saved.'});
    render(<RewardsView rows={rows} canWrite />);
    const save = screen.getByRole('button', {name: 'Save policy draft'});
    await userEvent.click(save);
    await screen.findByText('Draft saved.');
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Joining points'), '1');
    expect(save).toBeEnabled();
  });

  // Last: React holds every later action behind one that never answers.
  it('sends one request however often Save is clicked', async () => {
    vi.mocked(savePolicy).mockImplementation(() => new Promise<never>(() => {}));
    render(<RewardsView rows={rows} canWrite />);
    const save = screen.getByRole('button', {name: 'Save policy draft'});
    for (let i = 0; i < 3; i++) await userEvent.click(save);
    expect(savePolicy).toHaveBeenCalledTimes(1);
  });
});
