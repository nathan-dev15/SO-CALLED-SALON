import {act, fireEvent, render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {renderToString} from 'react-dom/server';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {availability, conflict, fakeApi, held, KUMAR, week} from '../../../../test/availability';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}, usePathname: () => '/partner/availability', useRouter: () => ({push: vi.fn(), refresh: vi.fn()})}));

beforeEach(() => {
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
const leaveTab = () => fireEvent.click(editor().getByRole('button', {name: 'Leave'}));
const addButton = () => editor().getByRole('button', {name: /^(Add leave|Adding)/});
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

  it('writes no style attribute in the server markup, and hides what is for later', async () => {
    const {element} = await open();
    const html = renderToString(element);
    expect(html).not.toContain('style=');
    expect(html).not.toMatch(/Booking rules|edit their own|A slot can start|This date only|Some hours|Undo/);
  });

  it('asks for one preview after typing stops, and never checks while typing', async () => {
    const {api} = await open();
    await preview().findByText('Reserved', {}, slow);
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
    endEvening('19:00');
    press('Fri');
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
    for (const name of ['Mon', 'Tue', 'Wed', 'Fri', 'Sat']) press(name);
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
      'PUT hours': (call) => (call.body.version === 'v9' ? {body: {version: 'v10', changed: true}} : {body: {error: {code: 'stale'}}, status: 409}),
    });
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
      'PUT hours': () => ({body: {error: {code: 'conflict'}}, status: 409}),
      'POST check': () => ({body: {conflicts: ++checks > 1 ? [conflict] : []}}),
    });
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
    expect(screen.queryByRole('button', {name: /^(Add leave|Remove)/})).not.toBeInTheDocument();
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
const actions = [
  {name: 'save hours', method: 'PUT', action: 'hours', reply: {version: 'v2', changed: true}, busy: /^Saving/, setup: () => endEvening('19:00'), button: () => saveButton()},
  {name: 'use salon hours', method: 'PUT', action: 'hours', reply: {version: 'v2', changed: true}, busy: /^Saving/, setup: () => hoursTab(), button: () => editor().getByRole('button', {name: /salon hours|^Saving/})},
  {name: 'add leave', method: 'POST', action: 'leave', reply: {added: 1}, busy: /^Adding/, setup: () => leaveTab(), button: () => addButton()},
  {name: 'remove leave', method: 'DELETE', action: 'leave', reply: {removed: 2}, busy: /^Removing/, setup: () => leaveTab(), button: () => editor().getByRole('button', {name: /^(Remove Trip|Removing)/})},
];
const board = {'GET board': () => ({body: availability({}, {own_hours: true, hours: week, leave: [{date: '2027-01-05', reason: 'Trip'}, {date: '2027-01-06', reason: 'Trip'}]})})};

describe.each(actions)('$name', ({method, action, reply, busy, setup, button}) => {
  const start = async () => {
    const gate = held(reply);
    const {api} = await open({...board, [`${method} ${action}`]: gate.reply});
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
    for (const other of screen.queryAllByRole('button', {name: /^(Save|Saving|Add leave|Adding|Remove|Removing|Use salon)/})) expect(other).toBeDisabled();
    expect(screen.getByRole('button', {name: 'Ravi'})).toBeDisabled();
    await finish(gate);
    expect(sent()).toHaveLength(1);
  });
});

describe('the phone save sheet', () => {
  it('sends one request and closes when the answer arrives', async () => {
    const gate = held({version: 'v2', changed: true});
    const {api} = await open({'PUT hours': gate.reply});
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

  it('stays open with the reason when the save is refused', async () => {
    await open({'POST check': () => ({body: {conflicts: [conflict]}})});
    endEvening('19:00');
    press('Save changes');
    const sheet = within(screen.getByRole('dialog'));
    fireEvent.click(sheet.getByRole('button', {name: 'Save'}));
    expect(await sheet.findByText(/Meena, Thu 31 Dec/)).toBeInTheDocument();
  });
});
