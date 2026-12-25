import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {createCategory, renameCategory, setCategoryActive} from './actions';
import {Categories} from './categories';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/categories'}));
vi.mock('./actions', () => ({createCategory: vi.fn(), renameCategory: vi.fn(), setCategoryActive: vi.fn()}));

beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
    this.querySelector<HTMLElement>('button, [href], input, select, textarea')?.focus();
  };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
});

const row = (id: string, name: string, active: boolean) => ({id, values: {name, description: `${name} services`, active, created_at: '2026-12-01T00:00:00Z', services: 3}});
const rows = [row('c1', 'Hair', true), row('c2', 'Spa', false)];

beforeEach(() => {
  for (const action of [createCategory, renameCategory, setCategoryActive]) vi.mocked(action as typeof createCategory).mockResolvedValue({ok: true, message: 'Done.'});
});

describe('categories screen', () => {
  it('lists active and retired categories with a status badge and offers no delete control', () => {
    render(<Categories rows={rows} canWrite />);
    expect(within(screen.getByRole('row', {name: /Hair/})).getByText('Active')).toBeInTheDocument();
    expect(within(screen.getByRole('row', {name: /Spa/})).getByText('Retired')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: /Delete/i})).not.toBeInTheDocument();
  });

  it('creates a category from the add form', async () => {
    render(<Categories rows={[]} canWrite />);
    expect(screen.getByText('No categories yet.')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Name'), 'Nails');
    await userEvent.click(screen.getByRole('button', {name: 'Create category'}));
    await vi.waitFor(() => expect(Object.fromEntries(vi.mocked(createCategory).mock.lastCall![1])).toMatchObject({name: 'Nails'}));
  });

  it('retires an active category only after confirming', async () => {
    render(<Categories rows={rows} canWrite />);
    const hair = within(screen.getByRole('row', {name: /Hair/}));
    await userEvent.click(hair.getByRole('button', {name: 'Retire'}));
    expect(setCategoryActive).not.toHaveBeenCalled();
    await userEvent.click(hair.getByRole('button', {name: 'Yes, retire'}));
    await vi.waitFor(() => expect(vi.mocked(setCategoryActive).mock.lastCall!.slice(0, 2)).toEqual(['c1', false]));
  });

  it('restores a retired category in one click', async () => {
    render(<Categories rows={rows} canWrite />);
    await userEvent.click(within(screen.getByRole('row', {name: /Spa/})).getByRole('button', {name: 'Restore'}));
    await vi.waitFor(() => expect(vi.mocked(setCategoryActive).mock.lastCall!.slice(0, 2)).toEqual(['c2', true]));
  });

  it('shows no write controls to a read-only admin', () => {
    render(<Categories rows={rows} canWrite={false} />);
    expect(screen.queryByRole('button', {name: 'Retire'})).not.toBeInTheDocument();
    expect(screen.queryByRole('form', {name: 'Add category'})).not.toBeInTheDocument();
  });
});
