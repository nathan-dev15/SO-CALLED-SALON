import {render, screen, within} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor} from './config';
import {ManagementPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

type Row = {id: string; values: Record<string, string>};

async function open(role: string, slug: string, rows: Row[]) {
  const mod = moduleFor(role, slug)!;
  stubBackend({
    SESSION_ENDPOINT: {body: {role, permissions: [mod.permission, mod.writePermission]}},
    [mod.endpoint]: {body: {rows}},
  });
  render(await ManagementPage({role, slug, query: {}}));
}

const choices = (label: string) =>
  within(screen.getByRole('combobox', {name: label}))
    .getAllByRole<HTMLOptionElement>('option')
    .filter(option => !option.disabled)
    .map(option => option.value);

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe.each([
  ['TENANT_ADMIN', 'salon'],
  ['STYLIST', 'profile'],
])('%s %s screen', (role, slug) => {
  it('offers only an edit form for the stored record', async () => {
    await open(role, slug, [{id: '1', values: {name: 'Asha', phone: '9000000000'}}]);
    expect(screen.getByRole('heading', {name: 'Edit record'})).toBeInTheDocument();
    expect(screen.queryByRole('heading', {name: 'Add record'})).not.toBeInTheDocument();
  });

  it('shows the empty state without any form when nothing is stored', async () => {
    await open(role, slug, []);
    expect(screen.getByText('No records found.')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Save'})).not.toBeInTheDocument();
  });
});

describe('list screens', () => {
  it('keeps the add form', async () => {
    await open('TENANT_ADMIN', 'services', []);
    expect(screen.getByRole('heading', {name: 'Add record'})).toBeInTheDocument();
  });

  it('offers stylist as the only staff role', async () => {
    await open('TENANT_ADMIN', 'staff', []);
    expect(choices('role')).toEqual(['STYLIST']);
  });

  it.each([
    ['TENANT_ADMIN', 'working-hours'],
    ['STYLIST', 'availability'],
  ])('offers the weekdays on %s %s', async (role, slug) => {
    await open(role, slug, []);
    expect(choices('day')).toEqual(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']);
  });
});
