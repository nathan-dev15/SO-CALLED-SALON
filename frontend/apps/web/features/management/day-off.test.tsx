import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {addDayOffAction, removeDayOffAction} from './day-off-actions';
import {addDays, failureFor, formatDate, messageFor, todayIST, validateDayOff} from './day-off-model';
import {DayOffPage} from './day-off-page';
import {PartnerDayOff} from '../partner/day-off';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  redirect: vi.fn(),
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const SELF = 'STYLIST_DAY_OFF_PATH';
const OWNER = 'TENANT_ADMIN_STYLISTS_PATH';
const asha = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0011';
const bala = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0012';
const gone = '19cbbb32-8f1a-4c9c-83fe-ded1c88f0013';
const dayId = '5f0c0000-0000-4000-8000-000000000001';
const stylistSession = {role: 'STYLIST', display_name: 'Asha', permissions: ['stylist.day-off.read', 'stylist.day-off.write']};
const ownerSession = {role: 'TENANT_ADMIN', display_name: 'Owner', permissions: ['tenant_admin.stylist-day-off.read', 'tenant_admin.stylist-day-off.write', 'tenant_admin.stylists.read']};
const soon = addDays(todayIST(), 10);
const later = addDays(todayIST(), 20);

type Call = {method: string; path: string; body?: unknown};

/** Fakes the backend. `answer` decides each day-off call; the list call returns `rows`. */
function backend(session: object, rows: object[], answer?: (call: Call) => Response | undefined) {
  const calls: Call[] = [];
  const fetchMock = stubBackend({SESSION_ENDPOINT: {body: session}});
  vi.stubEnv(SELF, `/${SELF}`);
  vi.stubEnv(OWNER, `/${OWNER}`);
  fetchMock.mockImplementation(async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input));
    const path = url.pathname.slice(1);
    const method = init?.method ?? 'GET';
    if (path === 'SESSION_ENDPOINT') return Response.json(session);
    if (path === OWNER && method === 'GET') {
      return Response.json({rows: [
        {id: asha, values: {name: 'Asha', email: 'a@example.test', status: 'active'}},
        {id: bala, values: {name: 'Bala', email: 'b@example.test', status: 'invited'}},
        {id: gone, values: {name: 'Chitra', email: 'c@example.test', status: 'disabled'}},
      ]});
    }
    const call = {method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined};
    calls.push(call);
    const answered = answer?.(call);
    if (answered) return answered;
    return method === 'GET' ? Response.json({rows}) : method === 'DELETE' ? new Response(null, {status: 204}) : Response.json({id: dayId, ...(call.body as object)}, {status: 201});
  });
  return calls;
}
const conflict = (code: string, extra: object = {}) => (call: Call) => (call.method === 'GET' ? undefined : Response.json({error: {code, ...extra}}, {status: 409}));

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
  revalidatePath.mockClear();
});

describe('day off rules', () => {
  const now = new Date('2026-12-17T10:00:00Z');
  it('accepts today and later, trims the note', () => {
    expect(validateDayOff('2026-12-17', '  Wedding ', now)).toEqual({ok: true, value: {date: '2026-12-17', note: 'Wedding'}});
    expect(validateDayOff('2027-12-18', '', now)).toEqual({ok: true, value: {date: '2027-12-18', note: ''}});
  });
  it('uses India time for "today"', () => {
    // 22:00 UTC is already the next day in India.
    expect(validateDayOff('2026-12-17', '', new Date('2026-12-17T22:00:00Z'))).toEqual({ok: false, message: 'Choose today or a later date.'});
  });
  it.each([
    [undefined, 'Choose a date.'],
    ['2026-02-30', 'Choose a date.'],
    ['17/12/2026', 'Choose a date.'],
    ['2026-12-16', 'Choose today or a later date.'],
    ['2028-01-01', 'Choose a date within the next year.'],
  ])('refuses %s', (date, message) => expect(validateDayOff(date, '', now)).toEqual({ok: false, message}));
  it('counts note characters, not code units', () => {
    expect(validateDayOff('2026-12-20', '😀'.repeat(120), now).ok).toBe(true);
    expect(validateDayOff('2026-12-20', 'x'.repeat(121), now)).toEqual({ok: false, message: 'The note can have at most 120 characters.'});
  });
  it('shows a date without moving it', () => {
    expect(formatDate('2027-01-14')).toBe('Thu, 14 Jan 2027');
  });
  it('maps statuses and codes to failures and messages', () => {
    expect(failureFor(409, {error: {code: 'day_off_has_bookings', upcoming_bookings: 2}})).toEqual({kind: 'has_bookings', count: 2});
    expect(failureFor(409, null)).toEqual({kind: 'conflict'});
    expect(failureFor(409, {error: {code: 'day_off_exists'}})).toEqual({kind: 'exists'});
    expect(failureFor(422, {})).toEqual({kind: 'invalid'});
    expect(failureFor(503, '')).toEqual({kind: 'unavailable'});
    expect(messageFor({kind: 'has_bookings', count: 1}, true)).toMatch(/1 upcoming booking, so it cannot be a day off\. Cancel or move them/);
    expect(messageFor({kind: 'has_bookings', count: null}, false)).toMatch(/upcoming bookings, so .* Ask the salon owner/);
  });
});

describe('day off actions', () => {
  it('adds the stylist\'s own day off and refreshes the page', async () => {
    const calls = backend(stylistSession, []);
    expect(await addDayOffAction(undefined, soon, ' Family ')).toEqual({ok: true, message: 'Day off added.'});
    expect(calls).toEqual([{method: 'POST', path: SELF, body: {date: soon, note: 'Family'}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/stylist/day-off');
  });

  it('adds a day off for the chosen stylist under the owner path', async () => {
    const calls = backend(ownerSession, []);
    expect(await addDayOffAction(asha, soon, '')).toEqual({ok: true, message: 'Day off added.'});
    expect(calls).toEqual([{method: 'POST', path: `${OWNER}/${asha}/day-off`, body: {date: soon, note: ''}}]);
    expect(revalidatePath).toHaveBeenCalledWith('/partner/stylist-day-off');
  });

  it('explains a 409 for upcoming bookings and says who can fix it', async () => {
    backend(stylistSession, [], conflict('day_off_has_bookings', {upcoming_bookings: 2}));
    const result = await addDayOffAction(undefined, soon, '');
    expect(result.ok).toBe(false);
    expect(result.message).toBe('This day has 2 upcoming bookings, so it cannot be a day off. Ask the salon owner to cancel or move them, then add the day off.');
    expect(revalidatePath).not.toHaveBeenCalled();
    backend(ownerSession, [], conflict('day_off_has_bookings', {upcoming_bookings: 1}));
    expect((await addDayOffAction(asha, soon, '')).message).toMatch(/^This day has 1 upcoming booking, .* Cancel or move them first/);
  });

  it('shows its own text for a duplicate, an unknown conflict and an outage', async () => {
    backend(stylistSession, [], conflict('day_off_exists'));
    expect((await addDayOffAction(undefined, soon, '')).message).toBe('A day off is already saved for this date.');
    backend(stylistSession, [], call => (call.method === 'GET' ? undefined : Response.json({error: {code: 'x', message: 'secret internals'}}, {status: 409})));
    expect((await addDayOffAction(undefined, soon, '')).message).toBe('This conflicts with a saved day off. Reload the page.');
    backend(stylistSession, [], call => (call.method === 'GET' ? undefined : new Response('<html>', {status: 502})));
    expect((await addDayOffAction(undefined, soon, '')).message).toBe('Service unavailable.');
  });

  it('does not call the backend for a past date or a bad stylist id', async () => {
    const calls = backend(ownerSession, []);
    expect(await addDayOffAction(asha, '2020-01-01', '')).toEqual({ok: false, message: 'Choose today or a later date.'});
    expect(await addDayOffAction('../x', soon, '')).toEqual({ok: false, message: 'The server did not accept this date. Choose today or a later date.'});
    expect(await addDayOffAction(5 as unknown as string, soon, '')).toEqual({ok: false, message: 'Invalid request.'});
    expect(calls).toEqual([]);
  });

  it('refuses the wrong role before any day-off call', async () => {
    const calls = backend(stylistSession, []);
    await expect(addDayOffAction(asha, soon, '')).rejects.toThrow('NOT_FOUND');
    backend({...stylistSession, permissions: ['stylist.day-off.read']}, []);
    await expect(addDayOffAction(undefined, soon, '')).rejects.toThrow('NOT_FOUND');
    expect(calls).toEqual([]);
  });

  it('removes a day off, and treats an already removed one as done', async () => {
    const calls = backend(stylistSession, []);
    expect(await removeDayOffAction(undefined, dayId)).toEqual({ok: true, message: 'Day off removed.'});
    expect(calls).toEqual([{method: 'DELETE', path: `${SELF}/${dayId}`}]);
    backend(stylistSession, [], call => (call.method === 'GET' ? undefined : new Response(null, {status: 404})));
    expect((await removeDayOffAction(undefined, dayId)).ok).toBe(true);
    backend(ownerSession, [], call => (call.method === 'GET' ? undefined : new Response(null, {status: 500})));
    expect(await removeDayOffAction(asha, dayId)).toEqual({ok: false, message: 'Service unavailable.'});
    expect(await removeDayOffAction(undefined, '../../x')).toEqual({ok: false, message: 'The server did not accept this date. Choose today or a later date.'});
  });

  it('removes under the stylist\'s own path for the owner', async () => {
    const calls = backend(ownerSession, []);
    await removeDayOffAction(asha, dayId);
    expect(calls).toEqual([{method: 'DELETE', path: `${OWNER}/${asha}/day-off/${dayId}`}]);
  });
});

describe('day off screens', () => {
  const rows = [{id: 'b', date: later, note: ''}, {id: 'a', date: soon, note: 'Family function'}];

  it('lists a stylist\'s days oldest first, with a form', async () => {
    backend(stylistSession, rows);
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    expect(screen.getByRole('heading', {level: 1, name: 'Day off'})).toBeInTheDocument();
    const items = within(screen.getByRole('list', {name: 'Scheduled days off'})).getAllByRole('listitem');
    expect(items.map(item => item.textContent)).toEqual([`${formatDate(soon)}Family functionRemove`, `${formatDate(later)}Remove`]);
    expect(screen.getByRole('button', {name: `Remove day off on ${formatDate(soon)}`})).toBeInTheDocument();
    expect(screen.getByLabelText('Date')).toHaveAttribute('min', todayIST());
    expect(screen.getByLabelText('Note (optional)')).toHaveAttribute('maxlength', '120');
    expect(screen.getByRole('navigation').textContent).toContain('Day off');
  });

  it('says so when there are none, and when the list cannot load', async () => {
    backend(stylistSession, []);
    const {unmount} = render(await DayOffPage({role: 'STYLIST', query: {}}));
    expect(screen.getByText('No days off scheduled.')).toBeInTheDocument();
    unmount();
    backend(stylistSession, [], () => new Response('{}', {status: 500}));
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    expect(screen.getByRole('alert')).toHaveTextContent('Service unavailable or invalid response');
    expect(screen.queryByRole('button', {name: 'Add day off'})).not.toBeInTheDocument();
  });

  it('lets the owner choose a stylist, skipping deactivated ones', async () => {
    const calls = backend(ownerSession, rows);
    render(await PartnerDayOff({query: {stylist: bala}}));
    const choices = within(screen.getByRole('navigation', {name: 'Choose a stylist'})).getAllByRole('link');
    expect(choices.map(link => link.textContent)).toEqual(['Asha', 'Bala']);
    expect(choices[1]).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('heading', {level: 2, name: 'Bala'})).toBeInTheDocument();
    expect(calls[0]).toMatchObject({method: 'GET', path: `${OWNER}/${bala}/day-off`});
    expect(choices[0]).toHaveAttribute('href', `/partner/stylist-day-off?stylist=${asha}`);
  });

  it('shows the first stylist for an unknown or deactivated choice', async () => {
    const calls = backend(ownerSession, []);
    render(await PartnerDayOff({query: {stylist: gone}}));
    expect(calls[0].path).toBe(`${OWNER}/${asha}/day-off`);
  });

  it('adds a day off from the form, then clears it', async () => {
    const calls = backend(stylistSession, []);
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    await userEvent.type(screen.getByLabelText('Date'), soon);
    await userEvent.type(screen.getByLabelText('Note (optional)'), 'Trip');
    await userEvent.click(screen.getByRole('button', {name: 'Add day off'}));
    expect(await screen.findByText('Day off added.')).toBeInTheDocument();
    expect(calls.at(-1)).toEqual({method: 'POST', path: SELF, body: {date: soon, note: 'Trip'}});
    expect(screen.getByLabelText('Date')).toHaveValue('');
  });

  it('keeps what was typed and shows an alert when the day has bookings', async () => {
    backend(stylistSession, [], conflict('day_off_has_bookings', {upcoming_bookings: 3}));
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    await userEvent.type(screen.getByLabelText('Date'), soon);
    await userEvent.click(screen.getByRole('button', {name: 'Add day off'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('This day has 3 upcoming bookings');
    expect(screen.getByLabelText('Date')).toHaveValue(soon);
  });

  it('removes a day off from the list', async () => {
    const calls = backend(stylistSession, rows);
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    await userEvent.click(screen.getByRole('button', {name: `Remove day off on ${formatDate(soon)}`}));
    expect(await screen.findByText('Day off removed.')).toBeInTheDocument();
    expect(calls.at(-1)).toEqual({method: 'DELETE', path: `${SELF}/a`});
  });

  it('is not served to the other role or without permission', async () => {
    backend(ownerSession, []);
    await expect(DayOffPage({role: 'STYLIST', query: {}})).rejects.toThrow('NOT_FOUND');
    backend({...stylistSession, permissions: []}, []);
    await expect(DayOffPage({role: 'STYLIST', query: {}})).rejects.toThrow('NOT_FOUND');
  });
});

describe('suspended salon banner on the day off screen', () => {
  const headline = 'This salon is suspended.';

  it('warns a stylist whose session says the salon is suspended, and the screen still works', async () => {
    backend({...stylistSession, salon_status: 'suspended'}, []);
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    const banner = screen.getByText(headline).closest('[role="alert"]');
    expect(banner).toHaveTextContent('This salon is suspended. Bookings are paused.');
    expect(banner).toHaveTextContent('Please contact the salon owner for details.');
    expect(screen.getByRole('button', {name: 'Add day off'})).toBeInTheDocument();
  });

  it.each([
    ['active', {salon_status: 'active'}],
    ['null', {salon_status: null}],
    ['absent', {}],
  ])('shows a stylist nothing when the salon status is %s', async (_label, status) => {
    backend({...stylistSession, ...status}, []);
    render(await DayOffPage({role: 'STYLIST', query: {}}));
    expect(screen.queryByText(headline)).not.toBeInTheDocument();
  });

  it('never gives the stylist wording to an owner, even if the session carried a status', async () => {
    backend({...ownerSession, salon_status: 'suspended'}, []);
    render(await PartnerDayOff({query: {}}));
    expect(screen.queryByText(/Bookings are paused/)).not.toBeInTheDocument();
  });

  const SUBSCRIPTION = 'TENANT_ADMIN_SUBSCRIPTIONS_PATH';
  const subscription = (subscription_status: string) => ({rows: [{id: 'sub', values: {subscription_status}}]});
  const asked = (calls: Call[]) => calls.some(call => call.path === SUBSCRIPTION);
  /** `backend`, with the owner's subscription endpoint switched on and answering through `reply`. */
  function withSubscription(session: object, reply: (call: Call) => Response) {
    vi.stubEnv(SUBSCRIPTION, `/${SUBSCRIPTION}`);
    return backend(session, [], call => (call.path === SUBSCRIPTION ? reply(call) : undefined));
  }

  describe('for an owner', () => {
    it('shows the owner wording while the subscription says the salon is suspended, and the screen still works', async () => {
      const calls = withSubscription(ownerSession, () => Response.json(subscription('suspended')));
      render(await PartnerDayOff({query: {}}));
      const banner = screen.getByText(headline).closest('[role="alert"]');
      expect(banner).toHaveTextContent(
        'This salon is suspended. It is hidden from customers and cannot be booked until the platform team reinstates it. Contact support if you did not expect this.',
      );
      expect(banner).not.toHaveTextContent(/salon owner/i);
      expect(asked(calls)).toBe(true);
      expect(screen.getByRole('navigation', {name: 'Choose a stylist'})).toBeInTheDocument();
    });

    it('shows nothing for an active salon', async () => {
      const calls = withSubscription(ownerSession, () => Response.json(subscription('active')));
      render(await PartnerDayOff({query: {}}));
      expect(asked(calls)).toBe(true);
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
    });

    it.each([
      ['an error answer', () => new Response('{}', {status: 500})],
      ['an unexpected shape', () => Response.json({rows: []})],
      [
        'an unreachable backend',
        () => {
          throw new TypeError('fetch failed');
        },
      ],
    ])('shows nothing, and the screen still loads, after %s', async (_label, reply) => {
      const calls = withSubscription(ownerSession, reply);
      render(await PartnerDayOff({query: {}}));
      expect(asked(calls)).toBe(true);
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
      expect(screen.getByRole('navigation', {name: 'Choose a stylist'})).toBeInTheDocument();
    });

    it('takes the banner from the subscription alone: a status on the session is ignored', async () => {
      withSubscription({...ownerSession, salon_status: 'suspended'}, () => Response.json(subscription('active')));
      render(await PartnerDayOff({query: {}}));
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
    });
  });

  describe('for a stylist, once the owner reads the subscription', () => {
    it('still warns from the session alone, whatever the subscription says, and never reads it', async () => {
      const calls = withSubscription({...stylistSession, salon_status: 'suspended'}, () => Response.json(subscription('active')));
      render(await DayOffPage({role: 'STYLIST', query: {}}));
      const banner = screen.getByText(headline).closest('[role="alert"]');
      expect(banner).toHaveTextContent('This salon is suspended. Bookings are paused.');
      expect(banner).toHaveTextContent('Please contact the salon owner for details.');
      expect(asked(calls)).toBe(false);
    });

    it('is not warned by a subscription that says suspended, which is the owner\'s to read', async () => {
      const calls = withSubscription({...stylistSession, salon_status: 'active'}, () => Response.json(subscription('suspended')));
      render(await DayOffPage({role: 'STYLIST', query: {}}));
      expect(screen.queryByText(headline)).not.toBeInTheDocument();
      expect(asked(calls)).toBe(false);
    });
  });
});

it('says the owner switched editing off only for that code', () => {
  const off = failureFor(403, {error: {code: 'stylist_editing_off'}});
  expect(messageFor(off, false)).toBe('Your salon owner has switched off editing, so this was not saved. Ask the owner to make the change.');
  expect(messageFor(failureFor(403, {error: {code: 'forbidden'}}), false)).toBe('You do not have permission to change days off.');
  expect(messageFor(failureFor(403, null), false)).toBe('You do not have permission to change days off.');
});
