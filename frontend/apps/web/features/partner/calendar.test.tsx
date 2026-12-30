import {fireEvent, render, screen, waitFor, within} from '@testing-library/react';
import {renderToString} from 'react-dom/server';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));

// 20:00 UTC on 29 December is already 30 December in the salon.
beforeEach(() => {
  vi.useFakeTimers({toFake: ['Date']});
  vi.setSystemTime(new Date('2026-12-29T20:00:00Z'));
  jar.get.mockReturnValue({value: 'test-token'});
});
afterEach(() => void vi.useRealTimers());

const booking = (id: string, over: Record<string, unknown> = {}) => ({
  id, stylist_id: 's1', branch_id: 'b1', customer_name: 'Meena', services: ['Haircut', 'Beard trim'],
  starts_at: '2026-12-30T10:30:00+05:30', ends_at: '2026-12-30T11:00:00+05:30', total: '280.00', status: 'confirmed', ...over,
});
const board = (over: Record<string, unknown> = {}) => ({
  salon_name: 'The Groom Room',
  branches: [{id: 'b1', name: 'Velachery'}, {id: 'b2', name: 'Adyar'}],
  stylists: [
    {id: 's1', name: 'Kumar', specialty: 'Barber', branch_ids: ['b1', 'b2']},
    {id: 's2', name: 'Ravi', specialty: '', branch_ids: ['b1']},
  ],
  bookings: [booking('abcdef12-0000-4000-8000-000000000001')],
  leave: [{stylist_id: 's2', date: '2026-12-31'}],
  closures: [{date: '2027-01-01', name: 'New Year'}],
  working_hours: [1, 2, 3, 4, 5, 6].flatMap((weekday) => [
    {weekday, start_minute: 540, end_minute: 780},
    {weekday, start_minute: 840, end_minute: 1200},
  ]),
  ...over,
});

const PERMISSION = 'tenant_admin.calendar.read';

async function open(reply: {body: unknown; status?: number} = {body: board()}) {
  const fetchMock = stubBackend({
    SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [PERMISSION], display_name: 'Asha'}},
    TENANT_ADMIN_CALENDAR_BOARD_PATH: reply,
    TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}},
  });
  const element = await PartnerPage({slug: 'calendar', query: {}});
  return {fetchMock, element, view: render(element)};
}

const boardCalls = (fetchMock: ReturnType<typeof stubBackend>) =>
  fetchMock.mock.calls.map(([input]) => new URL(String(input))).filter((url) => url.pathname === '/TENANT_ADMIN_CALENDAR_BOARD_PATH');
const day = (date: string) => document.querySelector<HTMLButtonElement>(`[data-date="${date}"]`)!;
const panel = () => within(screen.getByRole('region', {name: 'Bookings for the selected day'}));
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', {name}));

describe('owner calendar', () => {
  it('opens on the salon date, with one heading, and asks for whole weeks within 62 days', async () => {
    const {fetchMock} = await open();
    expect(screen.getAllByRole('heading', {level: 1})).toHaveLength(1);
    expect(screen.getByRole('heading', {level: 1})).toHaveTextContent('Calendar');
    expect(screen.getByRole('heading', {name: 'December 2026'})).toBeInTheDocument();
    expect(day('2026-12-30')).toHaveAccessibleName(/1 booking, today/);
    const [url] = boardCalls(fetchMock);
    expect(url!.searchParams.get('from')).toBe('2026-11-30');
    expect(url!.searchParams.get('to')).toBe('2027-01-24');
    expect(screen.getByRole('link', {name: 'Manage appointments'})).toHaveAttribute('href', '/partner/appointments');
  });

  it('writes no style attribute in the server markup (the CSP would drop it)', async () => {
    const {element} = await open();
    expect(renderToString(element)).not.toContain('style=');
  });

  it('shows the booking details with a short reference and no location', async () => {
    await open();
    const card = panel().getByRole('button', {name: /Meena/});
    expect(card).toHaveTextContent('Haircut + Beard trim');
    fireEvent.click(card);
    expect(card).toHaveAttribute('aria-expanded', 'true');
    for (const text of ['Kumar', 'Velachery', 'Confirmed', '₹280', 'ABCDEF12', '10:30 AM – 11:00 AM']) expect(panel().getByText(text)).toBeInTheDocument();
    expect(panel().queryByText('Location')).not.toBeInTheDocument();
    expect(panel().queryByText(/at home/i)).not.toBeInTheDocument();
  });

  it('places a booking on its salon-local date, not the UTC one', async () => {
    await open({body: board({bookings: [booking('x1', {starts_at: '2026-12-30T19:00:00Z', ends_at: '2026-12-30T19:30:00Z'})]})});
    expect(day('2026-12-31')).toHaveAccessibleName(/1 booking/);
    expect(day('2026-12-30')).toHaveAccessibleName(/0 bookings/);
  });

  it('filters by the booking branch and by stylist', async () => {
    await open({body: board({bookings: [booking('a'), booking('b', {branch_id: 'b2', customer_name: 'Farah'}), booking('c', {stylist_id: 's2', customer_name: 'Irfan'})]})});
    expect(panel().queryByText('Farah')).not.toBeInTheDocument();
    press(/^Ravi/);
    expect(panel().getByText('Irfan')).toBeInTheDocument();
    expect(panel().queryByText('Meena')).not.toBeInTheDocument();
    press(/All stylists/);
    press(/Choose branches, Velachery branch selected/);
    fireEvent.click(screen.getByRole('checkbox', {name: /Adyar/}));
    expect(panel().getByText('Farah')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox', {name: /Velachery/}));
    expect(screen.getByRole('checkbox', {name: /Adyar/})).toBeDisabled();
    fireEvent.keyDown(screen.getByRole('checkbox', {name: /Adyar/}), {key: 'Escape'});
    expect(screen.queryByRole('group', {name: 'Branches'})).not.toBeInTheDocument();
    expect(screen.getByRole('button', {name: /Choose branches/})).toHaveFocus();
  });

  it('marks closures and leave in the month and the side panel', async () => {
    await open();
    expect(day('2027-01-01')).toBeNull();
    press('Next month');
    await waitFor(() => expect(day('2027-01-01')).toHaveAccessibleName(/closed for New Year/));
    fireEvent.click(day('2027-01-01'));
    expect(panel().getByText('The salon is closed for New Year.')).toBeInTheDocument();
    fireEvent.click(day('2027-01-03'));
    expect(panel().getByText('The salon is closed.')).toBeInTheDocument();
  });

  it('shades breaks and grows the grid for a booking outside opening hours', async () => {
    await open({body: board({bookings: [booking('early', {starts_at: '2026-12-30T07:30:00+05:30', ends_at: '2026-12-30T08:00:00+05:30'})]})});
    press('Day');
    const event = screen.getByRole('button', {name: /Meena, .*7:30 AM to 8:00 AM, Kumar, Confirmed/});
    // The grid starts at 7 AM, and an hour is 76px.
    expect(event.style.top).toBe('38px');
    expect(screen.getByText('7 AM')).toBeInTheDocument();
    expect(screen.getAllByText('Break').length).toBeGreaterThan(0);
  });

  it('puts overlapping bookings side by side', async () => {
    await open({body: board({bookings: [booking('a'), booking('b', {customer_name: 'Farah'})]})});
    press('Week');
    const [first, second] = [screen.getByRole('button', {name: /^Meena,/}), screen.getByRole('button', {name: /^Farah,/})];
    expect(first!.style.left).toBe('calc(0% + 2px)');
    expect(second!.style.left).toBe('calc(50% + 2px)');
  });

  it('shows a pop-up for a mouse only, after a short wait', async () => {
    await open();
    fireEvent.pointerEnter(day('2026-12-30'), {pointerType: 'touch'});
    fireEvent.pointerEnter(day('2026-12-30'), {pointerType: 'mouse'});
    const popover = await screen.findByTestId('day-popover');
    expect(popover).toHaveTextContent('Meena');
    expect(popover).toHaveAttribute('aria-hidden', 'true');
    fireEvent.pointerLeave(day('2026-12-30'));
    expect(screen.queryByTestId('day-popover')).not.toBeInTheDocument();
  });

  it('loads other dates and keeps the view, the branches and the stylist', async () => {
    const {fetchMock} = await open();
    press(/Choose branches/);
    fireEvent.click(screen.getByRole('checkbox', {name: /All branches/}));
    press('Done');
    press(/^Kumar/);
    press('Week');
    press('Next week');
    expect(boardCalls(fetchMock)).toHaveLength(1);
    for (let i = 0; i < 4; i += 1) press('Next week');
    await waitFor(() => expect(boardCalls(fetchMock).at(-1)!.searchParams.get('from')).toBe('2027-02-01'));
    await waitFor(() => expect(screen.queryByText('Loading bookings…', {selector: 'p[aria-hidden]'})).not.toBeInTheDocument());
    expect(screen.getByRole('button', {name: 'Week'})).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', {name: /All branches selected/})).toBeInTheDocument();
    expect(screen.getByRole('button', {name: /^Kumar/})).toHaveAttribute('aria-pressed', 'true');
  });

  it('offers a retry when the load fails and never claims there are no appointments', async () => {
    const {fetchMock} = await open({body: {}, status: 500});
    expect(screen.getByRole('alert')).toHaveTextContent('could not be loaded');
    expect(screen.queryByText(/No appointments/)).not.toBeInTheDocument();
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [PERMISSION], display_name: 'Asha'}},
      TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: board()},
    });
    press('Try again');
    expect(await screen.findByRole('heading', {name: 'December 2026'})).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(fetchMock).toBeDefined();
  });

  it('treats a response that does not match the contract as a failed load', async () => {
    await open({body: board({bookings: [booking('a', {status: 'cancelled'})]})});
    expect(screen.getByRole('alert')).toHaveTextContent('could not be loaded');
  });

  it('keeps the screen and asks to sign in again when the sign-in has expired', async () => {
    await open();
    stubBackend({SESSION_ENDPOINT: {body: {}, status: 401}});
    press('Week');
    for (let i = 0; i < 6; i += 1) press('Next week');
    expect(await screen.findByRole('link', {name: /Sign in again/})).toHaveAttribute('href', '/partner/login');
    expect(screen.getByRole('button', {name: 'Week'})).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', {name: 'Try again'})).toBeInTheDocument();
  });

  it('explains an empty salon', async () => {
    await open({body: board({branches: [], stylists: [], bookings: [], leave: []})});
    expect(screen.getByRole('link', {name: 'Add a branch'})).toHaveAttribute('href', '/partner/branches');
    expect(screen.getByRole('link', {name: 'Add a stylist'})).toHaveAttribute('href', '/partner/stylists');
    press('Day');
    expect(screen.getByText('No stylists to show.')).toBeInTheDocument();
  });

  it('names the holiday in the pop-up', async () => {
    await open();
    press('Next month');
    await waitFor(() => expect(day('2027-01-01')).toHaveAccessibleName(/closed for New Year/));
    fireEvent.pointerEnter(day('2027-01-01'), {pointerType: 'mouse'});
    const popover = await screen.findByTestId('day-popover');
    expect(popover).toHaveTextContent('Closed for New Year.');
    expect(popover).not.toHaveTextContent('No appointments for this date.');
  });

  it('offers a booking that is later than the loaded dates, within the chosen filters', async () => {
    const later = [
      {stylist_id: 's1', branch_id: 'b2', date: '2027-02-10'},
      {stylist_id: 's1', branch_id: 'b1', date: '2027-03-05'},
    ];
    const {fetchMock} = await open({body: board({bookings: [], later})});
    press(/Next booking: Fri,? 5 Mar/);
    await waitFor(() => expect(boardCalls(fetchMock).at(-1)!.searchParams.get('from')).toBe('2027-03-01'));
    expect(screen.getByRole('heading', {name: 'March 2027'})).toBeInTheDocument();
  });

  it('reads the dates again when the owner comes back to the page', async () => {
    const {fetchMock} = await open();
    const comeBack = () => fireEvent(document, new Event('visibilitychange'));
    comeBack();
    expect(boardCalls(fetchMock)).toHaveLength(1);
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [PERMISSION], display_name: 'Asha'}},
      TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: board({bookings: [booking('new', {customer_name: 'Farah'})]})},
    });
    vi.setSystemTime(new Date('2026-12-29T20:01:00Z'));
    comeBack();
    expect(await panel().findByText('Farah')).toBeInTheDocument();
  });

  it('keeps what is shown when reading again fails', async () => {
    await open();
    const failing = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [PERMISSION], display_name: 'Asha'}},
      TENANT_ADMIN_CALENDAR_BOARD_PATH: {body: {}, status: 500},
    });
    vi.setSystemTime(new Date('2026-12-29T20:01:00Z'));
    fireEvent(document, new Event('visibilitychange'));
    await waitFor(() => expect(boardCalls(failing)).toHaveLength(1));
    expect(panel().getByText('Meena')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
