import {act, render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {DayOffPage} from './day-off-page';
import {ManagementPage} from './page';

/** The stylist's own forms: one request however a button is pressed. */
const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
  usePathname: () => '/stylist/availability',
  useRouter: () => ({push: vi.fn(), refresh: vi.fn()}),
}));

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

/** Signs in as a stylist. Writes wait until released; returns them. */
function backend(endpoint: string, area: string, rows: object[]) {
  const session = {role: 'STYLIST', display_name: 'Asha', permissions: [`stylist.${area}.read`, `stylist.${area}.write`]};
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv(endpoint, `/${endpoint}`);
  const writes: string[] = [];
  const waiting: (() => void)[] = [];
  fetchMock.mockImplementation(async (input: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(input)).pathname.slice(1);
    const method = init?.method ?? 'GET';
    if (path === 'SESSION_ENDPOINT') return Response.json(session);
    if (method === 'GET') return Response.json({rows});
    writes.push(method);
    await new Promise<void>((resolve) => waiting.push(resolve));
    return Response.json({});
  });
  return {writes, release: () => waiting.splice(0).forEach((resolve) => resolve())};
}

const twice = (button: HTMLElement) =>
  act(() => {
    button.click();
    button.click();
  });
const settle = () => act(() => new Promise((resolve) => setTimeout(resolve, 100)));

async function pressAll(button: () => HTMLElement, api: ReturnType<typeof backend>) {
  await waitFor(() => expect(api.writes).toHaveLength(1));
  api.release();
  await settle();
  // A second request queued behind the first would be sent now.
  api.release();
  await settle();
  expect(api.writes).toHaveLength(1);
  expect(button()).toBeEnabled();
}

describe('the stylist’s own hours', () => {
  const row = {id: '1', values: {day: 'Monday', start: '09:00', end: '18:00'}};
  const open = async () => {
    const api = backend('STYLIST_AVAILABILITY_PATH', 'availability', [row]);
    render(await ManagementPage({role: 'STYLIST', slug: 'availability', query: {}}));
    return api;
  };
  const form = (name: 'Add record' | 'Edit record') => screen.getByRole('heading', {name}).closest('form')!;
  const save = (name: 'Add record' | 'Edit record') => () => within(form(name)).getByRole('button', {name: /^Sav/});

  const fill = async () => {
    const add = within(form('Add record'));
    await userEvent.selectOptions(add.getByLabelText('day'), 'Tuesday');
    await userEvent.type(add.getByLabelText('start'), '09:00');
    await userEvent.type(add.getByLabelText('end'), '12:00');
  };

  it('adds once for two clicks in one tick', async () => {
    const api = await open();
    await fill();
    twice(save('Add record')());
    await pressAll(save('Add record'), api);
  });

  it('adds once for Enter followed by a click', async () => {
    const api = await open();
    await fill();
    save('Add record')().focus();
    await userEvent.keyboard('{Enter}');
    await userEvent.click(save('Add record')());
    await pressAll(save('Add record'), api);
  });

  it('saves an edit once for two clicks in one tick', async () => {
    const api = await open();
    twice(save('Edit record')());
    await pressAll(save('Edit record'), api);
  });
});

describe('the stylist’s own days off', () => {
  const open = async () => {
    const api = backend('STYLIST_DAY_OFF_PATH', 'day-off', [{id: 'd1', date: '2099-01-05', note: ''}]);
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    return api;
  };
  const add = () => screen.getByRole('button', {name: /^(Add day off|Saving)/});
  const remove = () => screen.getByRole('button', {name: /^Remove day off/});

  it('adds once for two clicks in one tick', async () => {
    const api = await open();
    await userEvent.type(screen.getByLabelText('Date'), screen.getByLabelText<HTMLInputElement>('Date').min);
    twice(add());
    await pressAll(add, api);
  });

  it('removes once for two clicks in one tick, and Add waits', async () => {
    const api = await open();
    twice(remove());
    await waitFor(() => expect(add()).toBeDisabled());
    await pressAll(remove, api);
  });
});
