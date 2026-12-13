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

  it('asks for one of the five marketplace categories on services', async () => {
    await open('TENANT_ADMIN', 'services', []);
    expect(choices('category')).toEqual(['Hair', 'Skin', 'Nails', 'Spa', 'Grooming']);
    expect(screen.getByRole('combobox', {name: 'category'})).toBeRequired();
  });

  it('keeps the stored category on the edit form of a service', async () => {
    await open('TENANT_ADMIN', 'services', [{id: '1', values: {name: 'Facial', category: 'Skin'}}]);
    const [add, edit] = screen.getAllByRole('combobox', {name: 'category'});
    expect(add).toHaveValue('');
    expect(edit).toHaveValue('Skin');
  });

  it('shows categories without any form, even with the write permission', async () => {
    await open('TENANT_ADMIN', 'categories', [{id: '1', values: {name: 'Hair', description: 'Cuts'}}]);
    expect(screen.getByRole('cell', {name: 'Cuts'})).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Save'})).not.toBeInTheDocument();
  });

  it.each([
    ['TENANT_ADMIN', 'working-hours'],
    ['STYLIST', 'availability'],
  ])('offers the weekdays on %s %s', async (role, slug) => {
    await open(role, slug, []);
    expect(choices('day')).toEqual(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']);
  });
});

describe('staff screen', () => {
  const permissions = ['tenant_admin.staff.read', 'tenant_admin.staff.write', 'tenant_admin.services.read'];
  beforeEach(() => {
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions}}, TENANT_ADMIN_SERVICES_PATH: {body: {}}});
  });

  it('is not found, even with the staff permissions', async () => {
    await expect(ManagementPage({role: 'TENANT_ADMIN', slug: 'staff', query: {}})).rejects.toThrow('NOT_FOUND');
  });

  it('is not linked from the menu', async () => {
    render(await ManagementPage({role: 'TENANT_ADMIN', slug: 'services', query: {}}));
    expect(screen.getAllByRole('link', {name: 'Services'}).length).toBeGreaterThan(0);
    expect(screen.queryByRole('link', {name: /staff/i})).not.toBeInTheDocument();
  });
});
