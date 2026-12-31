import {act, fireEvent, render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {renderToString} from 'react-dom/server';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {advanceBooking, availability, block, conflict, fakeApi, GROUP, held, HAIRCUT, KUMAR, rules, SHAVE, week} from '../../../../test/availability';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}, usePathname: () => '/partner/availability', useRouter: () => ({push: vi.fn(), refresh: vi.fn()})}));

/** 10 in the morning in India. Only the date is faked, so that waiting works as usual. */
const clock = (day: string) => vi.setSystemTime(new Date(`${day}T10:00:00+05:30`));
afterEach(() => vi.useRealTimers());

beforeEach(() => {
  vi.useFakeTimers({toFake: ['Date']});
  clock('2026-12-30');
  jar.get.mockReturnValue({value: 'test-token'});
  HTMLDialogElement.prototype.showModal = function () {this.setAttribute('open', '');};
  HTMLDialogElement.prototype.close = function () {this.removeAttribute('open');};
});

async function open(replies: Parameters<typeof fakeApi>[0] = {}, permissions?: string[]) {
  const api = fakeApi(replies, permissions);
  const element = await PartnerPage({slug: 'availability', query: {}});
  return {api, element, view: render(element)};
}

const editor = () => within(screen.getByRole('region', {name: 'Edit availability'}));
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', {name}));
const endEvening = (value: string) => fireEvent.change(screen.getByLabelText('Evening session to'), {target: {value}});
const saveButton = () => editor().getByRole('button', {name: /^(Save availability|Saving)/});
const hoursTab = () => fireEvent.click(editor().getByRole('button', {name: 'Working hours'}));
const leaveTab = () => fireEvent.click(editor().getByRole('button', {name: 'Leave and blocks'}));
const rulesTab = () => fireEvent.click(editor().getByRole('button', {name: 'Booking rules'}));
const weekly = () => fireEvent.click(editor().getByRole('button', {name: /^Every week/}));
const scopeTo = (name: RegExp) => fireEvent.click(editor().getByRole('button', {name}));
const dayChip = (name: string) => fireEvent.click(editor().getByRole('button', {name}));
const addButton = () => editor().getByRole('button', {name: /^(Block this time|Blocking)/});
const day = (date: string) => document.querySelector<HTMLButtonElement>(`[data-date="${date}"]`)!;
const preview = () => within(screen.getByRole('region', {name: 'What customers see'}));
const slow = {timeout: 3000};

describe('owner availability', () => {
  it('opens on tomorrow with one heading, the stylist’s hours and the preview', async () => {
    const {api} = await open();
    expect(screen.getByRole('heading', {level: 1})).toHaveTextContent('Availability');
    expect(editor().getByRole('heading', {level: 2})).toHaveTextContent('Thursday, 31 Dec');
    expect(screen.getByLabelText('Morning session from')).toHaveValue('09:00');
    expect(screen.getByRole('switch', {name: /Lunch break/})).toBeChecked();
    expect(screen.getByRole('switch', {name: 'Additional break'})).not.toBeChecked();
    expect(day('2026-12-31')).toHaveAccessibleName(/1 booking/);
    expect(day('2027-01-01')).toHaveAccessibleName(/New Year/);
    expect(await preview().findByText('Reserved', {}, slow)).toBeInTheDocument();
    expect(api.of('GET', 'board')[0]!.query.get('from')).toBe('2026-11-30');
  });

  it('writes no style attribute in the server markup, and offers no instant bookings', async () => {
    const {element} = await open();
    const html = renderToString(element);
    expect(html).not.toContain('style=');
    expect(html).toMatch(/edit their own/);
    expect(html).not.toMatch(/instant booking/i);
  });

  it('asks for one preview after typing stops, and never checks while typing', async () => {
    const {api} = await open();
    await preview().findByText('Reserved', {}, slow);
    weekly();
    for (const value of ['19:45', '19:30', '19:00']) {
      endEvening(value);
      await act(() => new Promise((resolve) => setTimeout(resolve, 100)));
    }
    expect(api.of('POST', 'preview')).toHaveLength(1);
    await waitFor(() => expect(api.of('POST', 'preview')).toHaveLength(2), slow);
    expect(api.of('POST', 'preview')[1]!.body.hours).toContainEqual({weekday: 4, start_minute: 840, end_minute: 1140});
    expect(api.of('POST', 'check')).toHaveLength(0);
    expect(preview().getByText(/includes unsaved changes/)).toBeInTheDocument();
  });

  it('says so plainly when the server limits requests', async () => {
    await open({'POST preview': () => ({body: {}, status: 429})});
    expect(await preview().findByText(/Too many requests/, {}, slow)).toBeInTheDocument();
  });

  it('checks and saves the chosen weekday only, then the chosen weekdays', async () => {
    const {api} = await open();
    expect(saveButton()).toBeDisabled();
    weekly();
    for (const name of ['Mon', 'Tue', 'Wed', 'Sat']) dayChip(name);
    endEvening('19:00');
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    expect(api.of('POST', 'check')).toHaveLength(1);
    const [put] = api.of('PUT', 'hours');
    expect(put!.body.version).toBe('v1');
    expect(put!.body.hours).toEqual(api.of('POST', 'check')[0]!.body.hours);
    const ends = (weekday: number) => put!.body.hours.filter((h: any) => h.weekday === weekday).map((h: any) => h.end_minute);
    expect([ends(3), ends(4), ends(5)]).toEqual([[780, 1200], [780, 1140], [780, 1140]]);
  });

  it('refuses a week with every day closed', async () => {
    await open();
    weekly();
    fireEvent.click(screen.getByRole('switch', {name: /Open for bookings/}));
    expect(screen.getByRole('alert')).toHaveTextContent('every day closed');
    expect(saveButton()).toBeDisabled();
  });

  it('asks before dropping unsaved changes', async () => {
    await open();
    endEvening('19:00');
    fireEvent.click(day('2026-12-30'));
    expect(screen.getByRole('alert')).toHaveTextContent('unsaved changes');
    press('Keep editing');
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    press('Ravi');
    press('Discard changes');
    expect(screen.getByLabelText('Evening session to')).toHaveValue('20:00');
  });

  it('shows the appointments a change would leave out, and does not save', async () => {
    const {api} = await open({'POST check': () => ({body: {conflicts: [conflict]}})});
    weekly();
    endEvening('19:00');
    fireEvent.click(saveButton());
    expect(await screen.findByText(/Meena, Thu 31 Dec, 10:30 AM to 11:00 AM/)).toBeInTheDocument();
    expect(api.of('PUT', 'hours')).toHaveLength(0);
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    endEvening('19:30');
    expect(screen.queryByText(/Meena, Thu 31 Dec/)).not.toBeInTheDocument();
  });

  it('does not add leave over an appointment', async () => {
    const {api} = await open({'POST check': () => ({body: {conflicts: [conflict]}})});
    leaveTab();
    fireEvent.click(addButton());
    expect(await screen.findByText(/Meena, Thu 31 Dec/)).toBeInTheDocument();
    expect(api.of('POST', 'leave')).toHaveLength(0);
  });

  it('on a stale save reloads the latest and keeps what was typed', async () => {
    let reads = 0;
    const {api} = await open({
      'GET board': () => ({body: availability({}, ++reads > 1 ? {version: 'v9', own_hours: true} : {})}),
      'PUT hours': (call) => (call.body.version === 'v9' ? {body: {version: 'v10', changed: true, rules_version: 'r1'}} : {body: {error: {code: 'stale_version'}}, status: 409}),
    });
    weekly();
    endEvening('19:00');
    fireEvent.click(saveButton());
    expect(await screen.findByText(/changed somewhere else/)).toBeInTheDocument();
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    await waitFor(() => expect(saveButton()).toBeEnabled());
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    expect(api.of('PUT', 'hours')[1]!.body.version).toBe('v9');
  });

  it('on a 409 for a new appointment lists it and keeps the draft', async () => {
    let checks = 0;
    await open({
      'PUT hours': () => ({body: {error: {code: 'booking_conflict'}}, status: 409}),
      'POST check': () => ({body: {conflicts: ++checks > 1 ? [conflict] : []}}),
    });
    weekly();
    endEvening('19:00');
    fireEvent.click(saveButton());
    expect(await screen.findByText(/Meena, Thu 31 Dec/)).toBeInTheDocument();
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    expect(screen.queryByText(/changed somewhere else/)).not.toBeInTheDocument();
  });

  it('keeps what was typed when the sign-in has expired', async () => {
    await open();
    leaveTab();
    fireEvent.change(screen.getByLabelText('Reason'), {target: {value: 'Family trip'}});
    jar.get.mockReturnValue(undefined);
    fireEvent.click(addButton());
    expect(await screen.findByRole('link', {name: /Sign in again/})).toHaveAttribute('href', '/partner/login');
    expect(screen.getByLabelText('Reason')).toHaveValue('Family trip');
    expect(addButton()).toBeEnabled();
  });

  it('keeps the draft and frees the buttons when the server cannot be reached', async () => {
    await open({'PUT hours': () => Promise.reject(new Error('offline'))});
    weekly();
    endEvening('19:00');
    fireEvent.click(saveButton());
    expect(await screen.findByText(/unavailable/)).toBeInTheDocument();
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    expect(saveButton()).toBeEnabled();
  });

  it('offers a retry after a failed load', async () => {
    let fail = true;
    await open({'GET board': () => (fail ? {body: {}, status: 500} : {body: availability()})});
    expect(screen.getByRole('alert')).toHaveTextContent('could not be loaded');
    expect(screen.queryByRole('region', {name: 'Edit availability'})).not.toBeInTheDocument();
    fail = false;
    press('Try again');
    expect(await screen.findByRole('region', {name: 'Edit availability'})).toBeInTheDocument();
  });

  it('explains a salon with no stylists', async () => {
    await open({'GET board': () => ({body: availability({stylists: [], bookings: []})})});
    expect(screen.getByRole('link', {name: 'Add a stylist'})).toHaveAttribute('href', '/partner/stylists');
  });

  it('offers no changes without the write permission', async () => {
    await open({}, ['tenant_admin.working-hours.read']);
    expect(screen.getByLabelText('Morning session from')).toBeDisabled();
    expect(screen.queryByRole('button', {name: /^Save/})).not.toBeInTheDocument();
    leaveTab();
    expect(screen.queryByRole('button', {name: /^(Block this time|Remove)/})).not.toBeInTheDocument();
  });

  it('lists upcoming leave as date ranges, not past leave, and the holidays', async () => {
    const leave = ['2026-12-28', '2026-12-29', '2027-01-05', '2027-01-06'].map((date) => ({date, reason: 'Trip'}));
    await open({'GET board': () => ({body: availability({}, {leave})})});
    leaveTab();
    expect(screen.getAllByRole('button', {name: /^Remove /})).toHaveLength(1);
    expect(screen.getByRole('button', {name: 'Remove Trip, Tue 5 Jan to Wed 6 Jan'})).toBeInTheDocument();
    expect(editor().getByText('New Year')).toBeInTheDocument();
    expect(screen.getByLabelText('First day')).toHaveAttribute('min', '2026-12-30');
    expect(screen.getByLabelText('Last day')).toHaveAttribute('max', '2027-12-31');
    fireEvent.change(screen.getByLabelText('First day'), {target: {value: '2026-12-29'}});
    expect(screen.getByRole('alert')).toHaveTextContent('in the past');
    expect(addButton()).toBeDisabled();
  });
});

/** Every save and delete: one request however it is pressed, progress on the button, and the others wait. */
const named = (name: RegExp) => () => editor().getByRole('button', {name});
const trip = [{date: '2027-01-05', reason: 'Trip'}, {date: '2027-01-06', reason: 'Trip'}];
const notice = () => fireEvent.click(screen.getByRole('button', {name: '30 min'}));
const actions = [
  {name: 'save date hours', method: 'PUT', action: 'date-hours', reply: {version: 'v2', changed: true, rules_version: 'r2'}, busy: /^Saving/, setup: () => endEvening('19:00'), button: () => saveButton()},
  {name: 'save weekly hours', method: 'PUT', action: 'hours', reply: {version: 'v2', changed: true, rules_version: 'r2'}, busy: /^Saving/, setup: () => {weekly(); endEvening('19:00');}, button: () => saveButton()},
  {name: 'close a week', method: 'POST', action: 'leave', reply: {added: 3}, busy: /^Saving/, setup: () => {scopeTo(/^This week/); fireEvent.click(screen.getByRole('switch', {name: /Open for bookings/}));}, button: () => saveButton()},
  {name: 'reset to weekly', method: 'PUT', action: 'date-hours', reply: {version: 'v2', changed: true, rules_version: 'r2'}, busy: /^Saving/, over: {date_hours: [{date: '2026-12-31', start_minute: 600, end_minute: 700}]}, setup: () => {}, button: named(/weekly schedule|^Saving/)},
  {name: 'use salon hours', method: 'PUT', action: 'hours', reply: {version: 'v2', changed: true, rules_version: 'r2'}, busy: /^Saving/, setup: () => hoursTab(), button: named(/salon hours|^Saving/)},
  {name: 'save interval', method: 'PUT', action: 'rules', reply: {version: 'r2', changed: true}, busy: /^Saving/, setup: () => press('30 min'), button: () => saveButton()},
  {name: 'add leave', method: 'POST', action: 'leave', reply: {added: 1}, busy: /^Blocking/, setup: () => leaveTab(), button: () => addButton()},
  {name: 'add a block', method: 'POST', action: 'blocks', reply: {added: 1, group_id: GROUP}, busy: /^Blocking/, setup: () => {leaveTab(); press('Some hours');}, button: () => addButton()},
  {name: 'remove leave', method: 'DELETE', action: 'leave', reply: {removed: 2}, busy: /^Removing/, over: {leave: trip}, setup: () => leaveTab(), button: named(/^(Remove Trip|Removing)/)},
  {name: 'remove a block', method: 'DELETE', action: 'blocks', reply: {removed: 1}, busy: /^Removing/, over: {blocks: [block('2027-01-05')]}, setup: () => leaveTab(), button: named(/^(Remove Training|Removing)/)},
  {name: 'save booking rules', method: 'PUT', action: 'rules', reply: {version: 'r2', changed: true}, busy: /^Saving/, setup: () => {rulesTab(); notice();}, button: named(/^(Save booking rules|Saving)/)},
];
const board = (over: Record<string, unknown> = {}) => ({'GET board': () => ({body: availability({}, {own_hours: true, hours: week, ...over})})});

describe.each(actions)('$name', ({method, action, reply, busy, setup, button, over}) => {
  const start = async () => {
    const gate = held(reply);
    const {api} = await open({...board(over), [`${method} ${action}`]: gate.reply});
    setup();
    return {api, gate, sent: () => api.of(method, action)};
  };
  const finish = async (gate: {release: () => void}) => {
    gate.release();
    await waitFor(() => expect(screen.queryByRole('button', {name: busy})).not.toBeInTheDocument());
  };

  it('sends one request for two clicks in one tick', async () => {
    const {sent, gate} = await start();
    const pressed = button();
    act(() => {
      pressed.click();
      pressed.click();
    });
    await waitFor(() => expect(sent()).toHaveLength(1));
    expect(button()).toBeDisabled();
    expect(button()).toHaveTextContent(busy);
    await finish(gate);
    expect(sent()).toHaveLength(1);
  });

  it('sends one request for a double click', async () => {
    const {sent, gate} = await start();
    await userEvent.dblClick(button());
    await waitFor(() => expect(sent()).toHaveLength(1));
    await finish(gate);
    expect(sent()).toHaveLength(1);
  });

  it('sends one request for Enter followed by a click, and holds the other saves', async () => {
    const {sent, gate} = await start();
    button().focus();
    await userEvent.keyboard('{Enter}');
    await userEvent.click(button());
    await waitFor(() => expect(sent()).toHaveLength(1));
    for (const other of screen.queryAllByRole('button', {name: /^(Save|Saving|Block this|Blocking|Remove|Removing|Use salon|Reset to)/})) expect(other).toBeDisabled();
    expect(screen.getByRole('button', {name: 'Ravi'})).toBeDisabled();
    await finish(gate);
    expect(sent()).toHaveLength(1);
  });
});

describe('the phone save sheet', () => {
  it('sends one request and closes when the answer arrives', async () => {
    const gate = held({version: 'v2', changed: true, rules_version: 'r2'});
    const {api} = await open({'PUT hours': gate.reply});
    weekly();
    endEvening('19:00');
    await userEvent.dblClick(screen.getByRole('button', {name: 'Save changes'}));
    const sheet = within(screen.getByRole('dialog'));
    const save = sheet.getByRole('button', {name: 'Save'});
    act(() => {
      save.click();
      save.click();
    });
    await waitFor(() => expect(api.of('PUT', 'hours')).toHaveLength(1));
    expect(sheet.getByRole('button', {name: /^Saving/})).toBeDisabled();
    gate.release();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.of('PUT', 'hours')).toHaveLength(1);
    expect(api.of('PUT', 'hours')[0]!.path).toBe(`/${KUMAR}/hours`);
  });

  it('saves once on the phone action bar for leave and rules, pressed twice in one tick', async () => {
    const gate = held({version: 'r2', changed: true});
    const {api} = await open({'PUT rules': gate.reply});
    rulesTab();
    press('30 min');
    const bar = screen.getAllByRole('button', {name: 'Save booking rules'}).at(-1)!;
    act(() => {
      bar.click();
      bar.click();
    });
    await waitFor(() => expect(api.of('PUT', 'rules')).toHaveLength(1));
    gate.release();
    await screen.findByText('Booking rules saved.');
    expect(api.of('PUT', 'rules')).toHaveLength(1);
  });

  it('blocks time once on the phone action bar, pressed twice in one tick', async () => {
    const gate = held({added: 1});
    const {api} = await open({'POST leave': gate.reply});
    leaveTab();
    const bar = screen.getAllByRole('button', {name: 'Block this time'}).at(-1)!;
    act(() => {
      bar.click();
      bar.click();
    });
    await waitFor(() => expect(api.of('POST', 'leave')).toHaveLength(1));
    gate.release();
    await screen.findByText(/Leave added/);
    expect(api.of('POST', 'leave')).toHaveLength(1);
  });

  it('stays open with the reason when the save is refused', async () => {
    await open({'POST check': () => ({body: {conflicts: [conflict]}})});
    endEvening('19:00');
    press('Save changes');
    const sheet = within(screen.getByRole('dialog'));
    fireEvent.click(sheet.getByRole('button', {name: 'Save'}));
    expect(await sheet.findByText(/Meena, Thu 31 Dec/)).toBeInTheDocument();
  });
});

describe('apply to a date, week or month', () => {
  it('saves this date only, with the dates and periods and the version', async () => {
    const {api} = await open();
    expect(saveButton()).toBeDisabled();
    endEvening('19:00');
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    expect(api.of('POST', 'check')[0]!.body).toEqual({date_hours: {dates: ['2026-12-31'], hours: [{start_minute: 540, end_minute: 780}, {start_minute: 840, end_minute: 1140}]}});
    expect(api.of('PUT', 'date-hours')[0]!.body).toEqual({version: 'v1', ...api.of('POST', 'check')[0]!.body.date_hours});
    expect(api.of('PUT', 'hours')).toHaveLength(0);
  });

  it('sends only today and later dates for a week', async () => {
    const {api} = await open();
    endEvening('19:00');
    scopeTo(/^This week/);
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    // The week of Monday 28 December; today is Wednesday 30.
    expect(api.of('PUT', 'date-hours')[0]!.body.dates).toEqual(['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02']);
  });

  it('sends every chosen weekday of a later month', async () => {
    const {api} = await open();
    fireEvent.click(screen.getByRole('button', {name: 'Next week'}));
    fireEvent.click(day('2027-01-04'));
    endEvening('19:00');
    scopeTo(/^This month/);
    // January's appointments are read first.
    await waitFor(() => expect(saveButton()).toBeEnabled());
    fireEvent.click(saveButton());
    await waitFor(() => expect(api.of('PUT', 'date-hours')).toHaveLength(1));
    const dates = api.of('PUT', 'date-hours')[0]!.body.dates;
    expect(dates).toHaveLength(26);
    expect(dates.every((d: string) => d >= '2027-01-01' && d <= '2027-01-31')).toBe(true);
  });

  it('cannot save a date that has passed', async () => {
    await open();
    fireEvent.click(day('2026-12-29'));
    endEvening('19:00');
    expect(saveButton()).toBeDisabled();
    expect(screen.getByRole('alert')).toHaveTextContent('passed');
  });

  it('saves full-day leave for a closed week', async () => {
    const {api} = await open();
    scopeTo(/^This week/);
    expect(saveButton()).toBeEnabled();
    fireEvent.click(screen.getByRole('switch', {name: /Open for bookings/}));
    fireEvent.click(saveButton());
    await screen.findByText(/Leave added/);
    const dates = ['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02'];
    expect(api.of('POST', 'check').map((c) => c.body)).toEqual([{leave: {dates}}]);
    expect(api.of('POST', 'leave').map((c) => c.body)).toEqual([{dates, reason: ''}]);
    expect(api.of('PUT', 'date-hours')).toHaveLength(0);
  });

  it('shows a date with its own hours, and resets it to the weekly schedule', async () => {
    const {api} = await open({'GET board': () => ({body: availability({}, {date_hours: [{date: '2026-12-31', start_minute: 600, end_minute: 900}]})})});
    expect(screen.getByLabelText('Morning session from')).toHaveValue('10:00');
    expect(editor().getByText(/This date has its own hours/)).toBeInTheDocument();
    expect(day('2026-12-31')).toHaveAccessibleName(/10 AM – 3 PM.*own hours/);
    press('Reset to weekly schedule');
    await screen.findByText('Date is back on the weekly schedule.');
    expect(api.of('POST', 'check')[0]!.body).toEqual({date_hours: {dates: ['2026-12-31'], hours: null}});
    expect(api.of('PUT', 'date-hours')[0]!.body).toEqual({version: 'v1', dates: ['2026-12-31'], hours: null});
  });
});

describe('closing and saving in one request', () => {
  const closeDay = () => fireEvent.click(screen.getByRole('switch', {name: /Open for bookings/}));

  it('closes a month with gaps in one request, and offers no undo that could remove other leave', async () => {
    const {api} = await open({'POST leave': () => ({body: {added: 26}})});
    fireEvent.click(screen.getByRole('button', {name: 'Next week'}));
    fireEvent.click(day('2027-01-04'));
    scopeTo(/^This month/);
    closeDay();
    await waitFor(() => expect(saveButton()).toBeEnabled());
    fireEvent.click(saveButton());
    await screen.findByText(/Leave added/);
    expect(api.of('POST', 'check')).toHaveLength(1);
    expect(api.of('POST', 'leave')).toHaveLength(1);
    expect(api.of('POST', 'leave')[0]!.body.dates).toHaveLength(26);
    expect(screen.queryByRole('button', {name: 'Undo'})).not.toBeInTheDocument();
  });

  it('undoes a closed week of unbroken dates, when all of them were new', async () => {
    const {api} = await open({'POST leave': () => ({body: {added: 4}}), 'DELETE leave': () => ({body: {removed: 4}})});
    scopeTo(/^This week/);
    closeDay();
    fireEvent.click(saveButton());
    await screen.findByText(/Leave added/);
    fireEvent.click(screen.getByRole('button', {name: 'Undo'}));
    await screen.findByText('Change undone.');
    expect(api.of('DELETE', 'leave')[0]!.query.toString()).toBe('from=2026-12-30&to=2027-01-02');
  });

  it('will not send closed days and a new slot interval as two requests', async () => {
    const {api} = await open();
    press('30 min');
    closeDay();
    expect(screen.getByRole('alert')).toHaveTextContent('slot interval');
    expect(saveButton()).toBeDisabled();
    expect(api.of('POST', 'leave')).toHaveLength(0);
  });

  it('saves date hours and the slot interval in one request, and undoes both in one', async () => {
    const {api} = await open();
    press('30 min');
    endEvening('19:00');
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    expect(api.of('PUT', 'date-hours')).toHaveLength(1);
    expect(api.of('PUT', 'date-hours')[0]!.body.slot_interval_minutes).toBe(30);
    expect(api.of('PUT', 'rules')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', {name: 'Undo'}));
    await screen.findByText('Change undone.');
    expect(api.of('PUT', 'date-hours')[1]!.body).toEqual({version: 'v2', dates: ['2026-12-31'], hours: null, slot_interval_minutes: 15});
  });

  it('saves weekly hours and the slot interval in one request', async () => {
    const {api} = await open();
    weekly();
    press('30 min');
    endEvening('19:00');
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    expect(api.of('PUT', 'hours')[0]!.body.slot_interval_minutes).toBe(30);
    expect(api.of('PUT', 'rules')).toHaveLength(0);
  });

  it('keeps both the hours and the interval when the one save is refused', async () => {
    await open({'PUT date-hours': () => ({body: {}, status: 422})});
    press('30 min');
    endEvening('19:00');
    fireEvent.click(saveButton());
    expect(await screen.findByText(/did not accept/)).toBeInTheDocument();
    expect(screen.queryByText(/slot interval was not/)).not.toBeInTheDocument();
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    expect(screen.getByRole('button', {name: '30 min'})).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('blocks', () => {
  it('shows a block on the day and lists it', async () => {
    await open({'GET board': () => ({body: availability({}, {blocks: [block('2026-12-31')]})})});
    expect(screen.getByRole('img', {name: /Day overview/})).toHaveTextContent('Training');
    expect(day('2026-12-31')).toHaveAccessibleName(/1 block/);
    leaveTab();
    expect(screen.getByRole('button', {name: 'Remove Training, Thu 31 Dec · 3:00 PM to 4:00 PM'})).toBeInTheDocument();
  });

  it('shows a block that runs past the loaded dates whole, and puts it back whole', async () => {
    // Read up to 30 January; the block runs into February.
    const dates = ['2027-01-29', '2027-01-30', '2027-01-31', '2027-02-01'];
    const {api} = await open({
      'GET board': () => ({body: availability({}, {blocks: dates.map((date) => block(date))})}),
      'DELETE blocks': () => ({body: {removed: 4}}),
    });
    leaveTab();
    press('Remove Training, Fri 29 Jan to Mon 1 Feb · 3:00 PM to 4:00 PM');
    await screen.findByText('Block removed.');
    fireEvent.click(screen.getByRole('button', {name: 'Undo'}));
    await screen.findByText('Change undone.');
    expect(api.of('POST', 'blocks')[0]!.body).toEqual({from: '2027-01-29', to: '2027-02-01', start_minute: 900, end_minute: 960, reason: 'Training'});
  });

  it('checks and adds some hours', async () => {
    const {api} = await open();
    leaveTab();
    press('Some hours');
    fireEvent.change(screen.getByLabelText('Reason'), {target: {value: ' Training '}});
    fireEvent.click(addButton());
    await screen.findByText(/Time blocked/);
    const body = {from: '2026-12-31', to: '2026-12-31', start_minute: 900, end_minute: 960};
    expect(api.of('POST', 'check')[0]!.body).toEqual({block: body});
    expect(api.of('POST', 'blocks')[0]!.body).toEqual({...body, reason: 'Training'});
  });

  it('refuses a block that ends first, or one for today that has already ended', async () => {
    const {api} = await open();
    leaveTab();
    press('Some hours');
    fireEvent.change(screen.getByLabelText('To'), {target: {value: '14:00'}});
    expect(screen.getByRole('alert')).toHaveTextContent('end time must be after');
    fireEvent.change(screen.getByLabelText('First day'), {target: {value: '2026-12-30'}});
    fireEvent.change(screen.getByLabelText('From'), {target: {value: '09:00'}});
    fireEvent.change(screen.getByLabelText('To'), {target: {value: '10:00'}});
    expect(screen.getByRole('alert')).toHaveTextContent('after the present time');
    expect(addButton()).toBeDisabled();
    expect(api.of('POST', 'blocks')).toHaveLength(0);
  });

  it('keeps what was typed when the block overlaps another', async () => {
    await open({'POST blocks': () => ({body: {error: {code: 'block_overlap'}}, status: 409})});
    leaveTab();
    press('Some hours');
    fireEvent.change(screen.getByLabelText('Reason'), {target: {value: 'Course'}});
    fireEvent.click(addButton());
    expect(await screen.findByText(/overlaps a block already saved/)).toBeInTheDocument();
    expect(screen.getByLabelText('Reason')).toHaveValue('Course');
  });
});

describe('booking rules', () => {
  it('saves notice, services and accepting with the rules version, and keeps the saved interval', async () => {
    const {api} = await open();
    rulesTab();
    press('30 min');
    fireEvent.click(screen.getByRole('checkbox', {name: /Shave/}));
    fireEvent.click(editor().getAllByRole('button', {name: 'Save booking rules'})[0]!);
    await screen.findByText('Booking rules saved.');
    expect(api.of('PUT', 'rules')[0]!.body).toEqual({version: 'r1', slot_interval_minutes: 15, advance_notice_minutes: 30, accepts_bookings: true, excluded_service_ids: [SHAVE]});
  });

  it('needs a service while accepting appointments', async () => {
    await open({'GET board': () => ({body: availability({}, {rules: rules({excluded_service_ids: [HAIRCUT]})})})});
    rulesTab();
    fireEvent.click(screen.getByRole('checkbox', {name: /Shave/}));
    expect(screen.getByRole('alert')).toHaveTextContent('at least one service');
    expect(editor().getByRole('button', {name: 'Save booking rules'})).toBeDisabled();
  });

  it('labels the interval as applying to every day and saves it from the hours tab', async () => {
    const {api} = await open();
    expect(editor().getByText(/Applies to every day/)).toBeInTheDocument();
    press('30 min');
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    expect(api.of('PUT', 'rules')[0]!.body).toMatchObject({version: 'r1', slot_interval_minutes: 30, advance_notice_minutes: 60});
    expect(api.of('PUT', 'date-hours')).toHaveLength(0);
  });

  it('asks before leaving a stylist with unsaved rules', async () => {
    await open();
    rulesTab();
    press('30 min');
    press('Ravi');
    expect(screen.getByRole('alert')).toHaveTextContent('unsaved changes');
  });

  it('keeps what was chosen when the rules were changed somewhere else', async () => {
    await open({'PUT rules': () => ({body: {error: {code: 'stale_version'}}, status: 409})});
    rulesTab();
    press('30 min');
    fireEvent.click(editor().getByRole('button', {name: 'Save booking rules'}));
    expect(await screen.findByText(/changed somewhere else/)).toBeInTheDocument();
    expect(screen.getByRole('button', {name: '30 min'})).toHaveAttribute('aria-pressed', 'true');
  });

  it('switches stylist editing off once for two presses in one tick', async () => {
    const gate = held({changed: true});
    const {api} = await open({'PUT settings': gate.reply});
    const control = screen.getAllByRole('switch', {name: /Stylists can edit their own/})[0]!;
    act(() => {
      control.click();
      control.click();
    });
    await waitFor(() => expect(api.of('PUT', 'settings')).toHaveLength(1));
    expect(control).toBeDisabled();
    gate.release();
    await screen.findByText('Only you can edit availability now.');
    expect(api.of('PUT', 'settings').map((c) => [c.path, c.body])).toEqual([['/settings', {stylists_can_edit: false}]]);
  });
});

describe('undo', () => {
  const undo = () => fireEvent.click(screen.getByRole('button', {name: 'Undo'}));

  it('undoes date hours with one more save, once', async () => {
    const {api} = await open();
    endEvening('19:00');
    fireEvent.click(saveButton());
    await screen.findByText('Availability saved.');
    const button = screen.getByRole('button', {name: 'Undo'});
    act(() => {
      button.click();
      button.click();
    });
    await screen.findByText('Change undone.');
    expect(api.of('PUT', 'date-hours')).toHaveLength(2);
    expect(api.of('PUT', 'date-hours')[1]!.body).toEqual({version: 'v2', dates: ['2026-12-31'], hours: null});
  });

  it('undoes a block and a rules save', async () => {
    const {api} = await open();
    leaveTab();
    press('Some hours');
    fireEvent.click(addButton());
    await screen.findByText(/Time blocked/);
    undo();
    await screen.findByText('Change undone.');
    expect(api.of('DELETE', 'blocks')[0]!.path).toBe(`/${KUMAR}/blocks/${GROUP}`);
    rulesTab();
    press('30 min');
    fireEvent.click(editor().getByRole('button', {name: 'Save booking rules'}));
    await screen.findByText('Booking rules saved.');
    undo();
    await screen.findByText('Change undone.');
    expect(api.of('PUT', 'rules')[1]!.body).toMatchObject({version: 'r2', advance_notice_minutes: 60});
  });

  it('offers no undo when some of the days were already on leave', async () => {
    await open({'POST leave': () => ({body: {added: 0}})});
    leaveTab();
    fireEvent.click(addButton());
    await screen.findByText(/already on leave/);
    expect(screen.queryByRole('button', {name: 'Undo'})).not.toBeInTheDocument();
  });
});

describe('a save whose answer is lost', () => {
  it('reloads before offering another save', async () => {
    let reads = 0;
    let fail = false;
    const {api} = await open({
      'GET board': () => {
        reads++;
        return fail ? {body: {}, status: 500} : {body: availability()};
      },
      'PUT date-hours': () => Promise.reject(new Error('timeout')),
    });
    endEvening('19:00');
    fail = true;
    fireEvent.click(saveButton());
    expect(await screen.findByText(/could not check whether it was saved/)).toBeInTheDocument();
    expect(saveButton()).toBeDisabled();
    expect(reads).toBe(2);
    fail = false;
    press('Reload');
    await waitFor(() => expect(saveButton()).toBeEnabled());
    expect(screen.getByLabelText('Evening session to')).toHaveValue('19:00');
    expect(api.of('PUT', 'date-hours')).toHaveLength(1);
  });
});

describe.each([
  ['the last day of a month', '2026-11-30', 'Tuesday, 1 Dec', '2026-11-30'],
  ['the last day of a year', '2026-12-31', 'Friday, 1 Jan', '2026-12-28'],
  ['a Saturday that opens on Monday of the next month', '2026-10-31', 'Monday, 2 Nov', '2026-10-26'],
])('a failed first load on %s', (_name, today, heading, from) => {
  it('shows the error without reading again, and loads on “Try again”', async () => {
    clock(today);
    let fail = true;
    const {api} = await open({'GET board': () => (fail ? {body: {}, status: 500} : {body: availability({today})})});
    expect(screen.getByRole('alert')).toHaveTextContent('could not be loaded');
    expect(screen.queryByText(/Loading availability/)).not.toBeInTheDocument();
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(api.of('GET', 'board')).toHaveLength(1);
    fail = false;
    press('Try again');
    const region = await screen.findByRole('region', {name: 'Edit availability'});
    expect(within(region).getByRole('heading', {level: 2})).toHaveTextContent(heading);
    expect(api.of('GET', 'board').at(-1)!.query.get('from')).toBe(from);
  });
});

it('does not turn hours nobody edited into an edit when an interval save is refused', async () => {
  let reads = 0;
  await open({
    'GET board': () => ({body: availability({}, ++reads > 1 ? {version: 'v9', date_hours: [{date: '2026-12-31', start_minute: 600, end_minute: 900}]} : {})}),
    'PUT rules': () => ({body: {error: {code: 'stale_version'}}, status: 409}),
  });
  press('30 min');
  fireEvent.click(saveButton());
  expect(await screen.findByText(/changed somewhere else/)).toBeInTheDocument();
  await waitFor(() => expect(saveButton()).toBeEnabled());
  expect(screen.getByLabelText('Morning session from')).toHaveValue('10:00');
});

describe('how far ahead customers can book', () => {
  const salon = () => within(screen.getByRole('region', {name: 'For the whole salon'}));
  const choose = (name: string) => fireEvent.click(salon().getByRole('button', {name}));
  const saveWindow = () => salon().getByRole('button', {name: /^(Save booking window|Saving)/});

  it('shows the server’s result for the chosen option before saving', async () => {
    const {api} = await open();
    rulesTab();
    expect(salon().getByRole('button', {name: '60 days'})).toHaveAttribute('aria-pressed', 'true');
    expect(salon().getByText('Open now until Sun 28 Feb.')).toBeInTheDocument();
    expect(saveWindow()).toBeDisabled();
    choose('2 weeks');
    expect(salon().getByText('Open now until Sun 10 Jan. Next dates open Mon 4 Jan.')).toBeInTheDocument();
    expect(salon().queryByText(/only that day is left/)).not.toBeInTheDocument();
    choose('1 week');
    expect(salon().getByText('Open now until Sun 3 Jan. Next dates open Mon 4 Jan.')).toBeInTheDocument();
    expect(salon().getByText(/by Sunday only that day is left/)).toBeInTheDocument();
    choose('1 month');
    expect(salon().getByText(/until Sun 24 Jan/)).toBeInTheDocument();
    expect(api.of('PUT', 'settings')).toHaveLength(0);
  });

  it('saves once for two presses in one tick', async () => {
    const gate = held({changed: true});
    let weeks: number | null = null;
    const {api} = await open({
      'GET board': () => ({body: availability({advance_booking: advanceBooking(weeks)})}),
      'PUT settings': async () => {
        const answer = await gate.reply();
        weeks = 2;
        return answer;
      },
    });
    rulesTab();
    choose('2 weeks');
    const button = saveWindow();
    act(() => {
      button.click();
      button.click();
    });
    await waitFor(() => expect(api.of('PUT', 'settings')).toHaveLength(1));
    expect(saveWindow()).toBeDisabled();
    expect(saveWindow()).toHaveTextContent('Saving');
    gate.release();
    await screen.findByText('Booking window saved.');
    expect(api.of('PUT', 'settings').map((c) => c.body)).toEqual([{advance_booking_weeks: 2}]);
    expect(salon().getByRole('button', {name: '2 weeks'})).toHaveAttribute('aria-pressed', 'true');
    expect(saveWindow()).toBeDisabled();
  });

  it('keeps the choice when the save fails, and sends null for 60 days', async () => {
    const {api} = await open({'GET board': () => ({body: availability({advance_booking: advanceBooking(1)})}), 'PUT settings': () => ({body: {}, status: 422})});
    rulesTab();
    choose('60 days');
    fireEvent.click(saveWindow());
    expect(await salon().findByText(/did not accept/)).toBeInTheDocument();
    expect(salon().getByRole('button', {name: '60 days'})).toHaveAttribute('aria-pressed', 'true');
    expect(api.of('PUT', 'settings')[0]!.body).toEqual({advance_booking_weeks: null});
  });

  it('cannot be changed without the write permission', async () => {
    await open({}, ['tenant_admin.working-hours.read']);
    rulesTab();
    expect(salon().getByRole('button', {name: '2 weeks'})).toBeDisabled();
    expect(salon().queryByRole('button', {name: /^Save/})).not.toBeInTheDocument();
  });

  it('words a date beyond the window in the preview', async () => {
    await open({'POST preview': () => ({body: {slots: [], closed_reason: 'too_far'}})});
    expect(await preview().findByText('Not open for booking yet.', {}, slow)).toBeInTheDocument();
  });
});
