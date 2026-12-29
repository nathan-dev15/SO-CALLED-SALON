import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {parseList} from '../list/query';
import {createCategory, renameCategory, setCategoryActive} from './actions';
import {AddCategory, CategoriesView} from './categories';
import {CATEGORIES} from './query';

const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/categories', useRouter: () => router}));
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

const GST = [{id: 'u1', code: '999721', name: 'Hair GST'}, {id: 'u2', code: '999722', name: 'Spa GST'}];
const row = (id: string, name: string, active: boolean, gst_code = '999721') => ({id, values: {name, description: `${name} care`, active, created_at: '2026-12-01T00:00:00Z', services: 3, gst_code}});
const rows = [row('c1', 'Hair', true), row('c2', 'Spa', false)];
const view = (canWrite = true, items = rows, gstCodes = GST) =>
  render(<CategoriesView query={parseList(CATEGORIES, {})} result={{rows: items, total: items.length, all: items.length, page: 1, options: {}}} canWrite={canWrite} gstCodes={gstCodes} />);
const manage = async (name: string) => {
  await userEvent.click(screen.getByRole('button', {name: `Manage ${name}`}));
  return within(screen.getByRole('dialog', {name}));
};
/** Several clicks on a save that has not answered yet. */
const clickThrice = async (button: HTMLElement) => {
  for (let i = 0; i < 3; i++) await userEvent.click(button);
};
const never = () => new Promise<never>(() => {});

beforeEach(() => {
  for (const action of [createCategory, renameCategory, setCategoryActive]) vi.mocked(action as typeof createCategory).mockReset().mockResolvedValue({ok: true, message: 'Done.'});
});

describe('categories list', () => {
  it('lists active and retired categories with a status and offers no delete control', () => {
    view();
    expect(within(screen.getByRole('row', {name: /Hair/})).getByText('Active')).toBeInTheDocument();
    expect(within(screen.getByRole('row', {name: /Spa/})).getByText('Retired')).toBeInTheDocument();
    expect(screen.getByText('2 categories')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: /Delete/i})).not.toBeInTheDocument();
  });

  it('says so when there are none', () => {
    view(true, []);
    expect(screen.getByRole('heading', {name: 'No categories yet.'})).toBeInTheDocument();
  });

  it('shows no write controls to a read-only admin', () => {
    view(false);
    expect(screen.queryByRole('button', {name: /Manage/})).not.toBeInTheDocument();
  });
});

describe('changing categories', () => {
  it('creates a category, then empties the form', async () => {
    render(<AddCategory />);
    await userEvent.click(screen.getByRole('button', {name: 'Add category'}));
    await userEvent.type(screen.getByLabelText('Name'), 'Nails');
    await userEvent.click(screen.getByRole('button', {name: 'Create category'}));
    await screen.findByText('Done.');
    expect(Object.fromEntries(vi.mocked(createCategory).mock.lastCall![1])).toMatchObject({name: 'Nails'});
    expect(screen.getByLabelText('Name')).toHaveValue('');
  });

  it('retires an active category only after confirming', async () => {
    view();
    const sheet = await manage('Hair');
    await userEvent.click(sheet.getByRole('button', {name: 'Retire'}));
    expect(setCategoryActive).not.toHaveBeenCalled();
    await userEvent.click(sheet.getByRole('button', {name: 'Yes, retire'}));
    await vi.waitFor(() => expect(vi.mocked(setCategoryActive).mock.lastCall!.slice(0, 2)).toEqual(['c1', false]));
  });

  it('creates one category however often the button is clicked', async () => {
    vi.mocked(createCategory).mockImplementation(never);
    render(<AddCategory />);
    await userEvent.click(screen.getByRole('button', {name: 'Add category'}));
    await userEvent.type(screen.getByLabelText('Name'), 'Nails');
    const create = screen.getByRole('button', {name: 'Create category'});
    await clickThrice(create);
    expect(create).toBeDisabled();
    expect(createCategory).toHaveBeenCalledTimes(1);
  });

  it('saves a rename once', async () => {
    vi.mocked(renameCategory).mockImplementation(never);
    view();
    const save = (await manage('Hair')).getByRole('button', {name: 'Save'});
    await clickThrice(save);
    expect(renameCategory).toHaveBeenCalledTimes(1);
  });

  it('restores a retired category once', async () => {
    vi.mocked(setCategoryActive).mockImplementation(never);
    view();
    const restore = (await manage('Spa')).getByRole('button', {name: 'Restore'});
    await clickThrice(restore);
    expect(setCategoryActive).toHaveBeenCalledTimes(1);
    expect(vi.mocked(setCategoryActive).mock.lastCall!.slice(0, 2)).toEqual(['c2', true]);
  });
});

describe('a category GST code', () => {
  it('offers the active salon-service codes and a None choice', async () => {
    render(<AddCategory gstCodes={GST} />);
    await userEvent.click(screen.getByRole('button', {name: 'Add category'}));
    const select = screen.getByLabelText('GST code');
    expect(within(select).getByRole('option', {name: 'None'})).toBeInTheDocument();
    expect(within(select).getByRole('option', {name: /999721/})).toBeInTheDocument();
    expect(within(select).getByRole('option', {name: /999722/})).toBeInTheDocument();
  });

  it('sends the chosen gst_code_id when creating', async () => {
    render(<AddCategory gstCodes={GST} />);
    await userEvent.click(screen.getByRole('button', {name: 'Add category'}));
    await userEvent.type(screen.getByLabelText('Name'), 'Nails');
    await userEvent.selectOptions(screen.getByLabelText('GST code'), 'u1');
    await userEvent.click(screen.getByRole('button', {name: 'Create category'}));
    await vi.waitFor(() => expect(createCategory).toHaveBeenCalled());
    expect(Object.fromEntries(vi.mocked(createCategory).mock.lastCall![1])).toMatchObject({name: 'Nails', gst_code_id: 'u1'});
  });

  it('sends an empty gst_code_id for None', async () => {
    render(<AddCategory gstCodes={GST} />);
    await userEvent.click(screen.getByRole('button', {name: 'Add category'}));
    await userEvent.type(screen.getByLabelText('Name'), 'Nails');
    await userEvent.click(screen.getByRole('button', {name: 'Create category'}));
    await vi.waitFor(() => expect(createCategory).toHaveBeenCalled());
    expect(Object.fromEntries(vi.mocked(createCategory).mock.lastCall![1]).gst_code_id).toBe('');
  });

  it('preselects the current code and shows it on the row', async () => {
    view(true, [row('c1', 'Hair', true, '999722')]);
    expect(within(screen.getByRole('row', {name: /Hair/})).getByText('999722')).toBeInTheDocument();
    const select = (await manage('Hair')).getByLabelText('GST code') as HTMLSelectElement;
    expect(select.value).toBe('u2');
  });
});
