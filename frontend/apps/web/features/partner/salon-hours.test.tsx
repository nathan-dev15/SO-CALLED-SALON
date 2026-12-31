import {act, render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {moduleFor} from '../management/config';
import {PartnerPage} from './page';

/** The salon's Working hours and Holidays screens: one request a press, and the bookings a change would break. */
const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {throw new Error('NOT_FOUND');},
  usePathname: () => '/partner/working-hours',
  useRouter: () => ({push: vi.fn(), refresh: vi.fn()}),
}));

beforeAll(() => {
  const d = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', '');};
  d.close = function (this: HTMLDialogElement) {this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

type Answer = {body: unknown; status?: number};

/** Shows a screen. Every write gets `answer`, once `release` is called. */
async function open(slug: string, rows: object[], answer: Answer = {body: {}}) {
  const mod = moduleFor('TENANT_ADMIN', slug)!;
  const session = {role: 'TENANT_ADMIN', permissions: [mod.permission, mod.writePermission], display_name: 'Asha'};
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv(mod.endpoint, `/${mod.endpoint}`);
  vi.stubEnv('TENANT_ADMIN_SUBSCRIPTIONS_PATH', '/subscriptions');
  const writes: string[] = [];
  const waiting: (() => void)[] = [];
  fetchMock.mockImplementation(async (input: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(input)).pathname.slice(1);
    const method = init?.method ?? 'GET';
    if (path === 'SESSION_ENDPOINT') return Response.json(session);
    if (path === 'subscriptions') return Response.json({rows: [{id: 's', values: {subscription_status: 'active'}}]});
    if (method === 'GET') return Response.json({rows});
    writes.push(method);
    await new Promise<void>((resolve) => waiting.push(resolve));
    return Response.json(answer.body, {status: answer.status ?? 200});
  });
  render(await PartnerPage({slug, query: {}}));
  return {writes, release: () => waiting.splice(0).forEach((resolve) => resolve())};
}

const settle = () => act(() => new Promise((resolve) => setTimeout(resolve, 100)));
const panel = () => within(screen.getByRole('dialog'));

const screens = [
  {slug: 'working-hours', add: 'Add hours', row: {id: '1', values: {day: 'Monday', start: '09:00', end: '18:00'}}, fill: async () => {
    await userEvent.selectOptions(panel().getByLabelText('day'), 'Tuesday');
    await userEvent.type(panel().getByLabelText('start'), '09:00');
    await userEvent.type(panel().getByLabelText('end'), '12:00');
  }, field: 'end', typed: '12:00'},
  {slug: 'holidays', add: 'Add holiday', row: {id: '1', values: {name: 'Pongal', date: '2027-01-15'}}, fill: async () => {
    await userEvent.type(panel().getByLabelText('name'), 'Repairs');
    await userEvent.type(panel().getByLabelText('date'), '2027-02-01');
  }, field: 'name', typed: 'Repairs'},
];

const booking = (id: number) => ({id: `b${id}`, customer_name: `Meena ${id}`, stylist_name: 'Kumar', starts_at: '2026-12-31T10:30:00+05:30', ends_at: '2026-12-31T11:00:00+05:30'});
const clash = {body: {error: {code: 'booking_conflict', conflicts: [booking(1), booking(2)], total: 5}}, status: 409};

describe.each(screens)('$slug', ({slug, add, row, fill, field, typed}) => {
  it.each(['add', 'edit'])('sends one request for two presses in one tick on %s', async (kind) => {
    const api = await open(slug, [row]);
    await userEvent.click(screen.getByRole('button', {name: kind === 'add' ? add : 'Edit'}));
    if (kind === 'add') await fill();
    const button = panel().getByRole('button', {name: 'Save'});
    act(() => {
      button.click();
      button.click();
    });
    await waitFor(() => expect(api.writes).toHaveLength(1));
    expect(button).toBeDisabled();
    api.release();
    await settle();
    // A second request queued behind the first would be sent now.
    api.release();
    await settle();
    expect(api.writes).toHaveLength(1);
  });

  it('lists the bookings in the way, and keeps what was typed', async () => {
    const api = await open(slug, [row], clash);
    await userEvent.click(screen.getByRole('button', {name: add}));
    await fill();
    await userEvent.click(panel().getByRole('button', {name: 'Save'}));
    await waitFor(() => expect(api.writes).toHaveLength(1));
    api.release();
    const message = await panel().findByText(/Reschedule or cancel these bookings first/);
    expect(message).toHaveTextContent('Meena 1 with Kumar, Thu 31 Dec, 10:30 AM to 11:00 AM');
    expect(message).toHaveTextContent('Meena 2 with Kumar');
    expect(message).toHaveTextContent('and 3 more');
    expect(message).toHaveClass('whitespace-pre-line');
    expect(panel().getByLabelText(field)).toHaveValue(typed);
  });
});
