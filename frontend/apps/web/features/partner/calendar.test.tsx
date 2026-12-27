import {render, screen, within} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor} from '../management/config';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

const event = {id: crypto.randomUUID(), title: 'Meena — Haircut', starts_at: '2026-12-26T10:00:00+05:30', ends_at: '2026-12-26T11:00:00+05:30', stylist_id: 's1', stylist_name: 'Asha', status: 'confirmed'};

async function open(slug: string) {
  const mod = moduleFor('TENANT_ADMIN', slug)!;
  stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [mod.permission], display_name: 'Asha'}}, [mod.endpoint]: {body: [event]}, TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}}});
  render(await PartnerPage({slug, query: {from: '2026-12-26'}}));
}

describe('owner calendars', () => {
  it('shows a date picker set to the chosen week and seven day columns', async () => {
    await open('calendar');
    expect(screen.getByDisplayValue('2026-12-26')).toBeInTheDocument();
    expect(screen.getAllByRole('heading', {level: 3})).toHaveLength(7);
  });

  it('offers a stylist picker only on the stylist calendar', async () => {
    await open('calendar');
    expect(screen.queryByRole('combobox', {name: /stylist/i})).not.toBeInTheDocument();
    await open('stylist-calendar');
    expect(screen.getByRole('combobox', {name: /stylist/i})).toBeInTheDocument();
  });
});
