import {act, fireEvent, render, screen, waitFor, within} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import type {Salon} from '../marketplace/model';
import type {Appointment} from './model';
import {availability, availableDates, confirmHold, createHold, releaseHold} from './actions';
import {BookingWizard} from './wizard';

vi.mock('./actions', () => ({availability: vi.fn(), availableDates: vi.fn(), createHold: vi.fn(), confirmHold: vi.fn(), releaseHold: vi.fn()}));
vi.mock('next/link', () => ({default: ({children, href}: {children: React.ReactNode; href: string}) => <a href={href}>{children}</a>}));

const salon = {
  id: 'salon-1', name: 'Test Salon',
  services: [{id: 'cut', name: 'Haircut', price: 500, minutes: 30}, {id: 'dye', name: 'Colour', price: 900, minutes: 60}],
  stylists: [{id: 'sty-1', name: 'Asha'}, {id: 'sty-2', name: 'Ravi'}],
} as unknown as Salon;
const current: Appointment = {
  id: 'appt-1', salon_id: 'salon-1', salon_name: 'Test Salon', status: 'confirmed', total: 500, can_cancel: true, can_reschedule: true,
  start: '2099-02-01T10:00:00+05:30', end: '2099-02-01T10:30:00+05:30', stylist_id: 'sty-2', stylist_name: 'Ravi', services: ['Haircut'],
};
const other = (n: number): Appointment => ({...current, id: `o${n}`, start: `2099-03-0${n}T10:00:00+05:30`, end: `2099-03-0${n}T10:30:00+05:30`});

const open = (dates: string[], next: string | null = null) => ({ok: true as const, data: {dates, open_until: '2099-02-08', next_opening: next}});
const pickDate = async (name = /5 Feb/) => fireEvent.click(await screen.findByRole('button', {name}));

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(availableDates).mockResolvedValue(open(['2099-02-05']));
});

describe('reschedule wizard', () => {
  it('is labelled, preselected and shows stylist and services', () => {
    render(<BookingWizard salon={salon} rescheduleId="appt-1" current={current} appointments={[current]} />);
    expect(screen.getByRole('heading', {name: 'Rescheduling'})).toBeInTheDocument();
    expect(screen.getByTestId('reschedule-panel')).toHaveTextContent('Ravi');
    expect(screen.getByTestId('reschedule-panel')).toHaveTextContent('Haircut');
    expect(screen.getByLabelText(/Haircut/)).toBeChecked();
    expect(screen.getByLabelText(/Colour/)).not.toBeChecked();
    expect(screen.getByLabelText(/Stylist/)).toHaveValue('sty-2');
  });

  it('keeps reschedule_id in the availability and hold requests', async () => {
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]});
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 500, currency: 'INR', stylist_name: 'Ravi', services: ['Haircut']}});
    render(<BookingWizard salon={salon} rescheduleId="appt-1" current={current} appointments={[current]} />);
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    expect(vi.mocked(availability).mock.calls[0][0]).toMatchObject({reschedule_id: 'appt-1', service_ids: ['cut'], stylist_id: 'sty-2'});
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText('3. Review reservation');
    expect(vi.mocked(createHold).mock.calls[0][0]).toMatchObject({reschedule_id: 'appt-1'});
    expect(screen.getByText(/New total/)).toHaveTextContent('\u20b9500');
    expect(screen.getByText(/original price of \u20b9500 applies/)).toBeInTheDocument();
  });

  it('says changed services use current prices', async () => {
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]});
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 1400, currency: 'INR'}});
    render(<BookingWizard salon={salon} rescheduleId="appt-1" current={current} appointments={[current]} />);
    fireEvent.click(screen.getByLabelText(/Colour/));
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText(/today's prices/);
  });

  it('blocks a slot that overlaps another appointment, but not the one being moved', async () => {
    const clash = {...other(1), start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'};
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:15:00+05:30', end: '2099-02-05T10:45:00+05:30'}]});
    render(<BookingWizard salon={salon} rescheduleId="appt-1" current={current} appointments={[current, clash]} />);
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    expect(await screen.findByRole('alert')).toHaveTextContent('overlaps another appointment');
    expect(screen.getByText('Reserve temporarily')).toBeDisabled();
  });
});

describe('new booking at the upcoming limit', () => {
  it('shows the limit message instead of the wizard', async () => {
    render(<BookingWizard salon={salon} appointments={[1, 2, 3, 4, 5].map(other)} />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('5 upcoming appointments'));
    expect(screen.queryByText('Find available slots')).toBeNull();
  });
  it('still lets a reschedule start', () => {
    render(<BookingWizard salon={salon} rescheduleId="o1" current={other(1)} appointments={[1, 2, 3, 4, 5].map(other)} />);
    expect(screen.getByText('Find available slots')).toBeInTheDocument();
  });
});

describe('hold flow rules (M7 to M9)', () => {
  const slots = {ok: true as const, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]};
  const held = {ok: true as const, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 500, currency: 'INR' as const}};
  async function toReview() {
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText('3. Review reservation');
  }

  it('drops the request id after a 409 so the retry is a new request', async () => {
    vi.mocked(availability).mockResolvedValue(slots);
    vi.mocked(createHold).mockResolvedValueOnce({ok: false, error: 'taken', status: 409} as never).mockResolvedValue(held);
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText('taken');
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText('3. Review reservation');
    const [first, second] = vi.mocked(createHold).mock.calls.map(c => (c[0] as {request_id: string}).request_id);
    expect(second).not.toBe(first);
  });

  it('says the appointment is booked when release finds it confirmed', async () => {
    vi.mocked(availability).mockResolvedValue(slots);
    vi.mocked(createHold).mockResolvedValue(held);
    vi.mocked(releaseHold).mockResolvedValue({ok: true, data: {released: false}});
    await toReview();
    fireEvent.click(screen.getByText('Release / restart'));
    await screen.findByText(/already booked/);
    expect(screen.getByText(/View appointments/)).toBeInTheDocument();
  });

  it('keeps the confirm button usable at 0 seconds', async () => {
    vi.mocked(availability).mockResolvedValue(slots);
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {...held.data, expires_at: '2000-01-01T00:00:00+05:30'}});
    await toReview();
    expect(screen.getByText('Confirm appointment')).toBeEnabled();
  });

  it('counts down in a timer, which a screen reader does not read out every second', async () => {
    vi.mocked(availability).mockResolvedValue(slots);
    vi.mocked(createHold).mockResolvedValue(held);
    await toReview();
    expect(screen.getByRole('timer')).toHaveTextContent(/^Hold expires in \d+s$/);
    expect(document.querySelector('[aria-live="polite"]')).toBeNull();
    expect(screen.queryByText('Hold expired. Refresh availability.')).not.toBeInTheDocument();
  });

  it('announces the expiry once, as a status message, in place of the timer', async () => {
    vi.mocked(availability).mockResolvedValue(slots);
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {...held.data, expires_at: '2000-01-01T00:00:00+05:30'}});
    await toReview();
    expect(screen.getByText('Hold expired. Refresh availability.')).toHaveAttribute('role', 'status');
    expect(screen.queryByRole('timer')).not.toBeInTheDocument();
  });
});

describe('confirmation', () => {
  it('says which salon, when and for how much, and not only a reference', async () => {
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]});
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 500, currency: 'INR'}});
    vi.mocked(confirmHold).mockResolvedValue({ok: true, data: {...current, id: 'appt-9', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}});
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    fireEvent.click(await screen.findByText('Confirm appointment'));
    expect(await screen.findByRole('heading', {name: 'Appointment confirmed'})).toBeInTheDocument();
    expect(screen.getByText('Test Salon · 5 Feb 2099, 10:00 am IST · ₹500')).toBeInTheDocument();
    expect(screen.getByText('Reference: appt-9')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: /View appointments/})).toHaveAttribute('href', '/account/appointments');
  });
});

describe('prices', () => {
  it('are grouped, with paise shown, in the service list and in the quoted total', async () => {
    const pricey = {id: 'salon-1', name: 'Test Salon', services: [{id: 'cut', name: 'Haircut', price: 1250, minutes: 30}], stylists: []} as unknown as Salon;
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]});
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 1250.5, currency: 'INR'}});
    render(<BookingWizard salon={pricey} />);
    expect(screen.getByText(/Haircut · /)).toHaveTextContent('Haircut · ₹1,250 · 30 min');
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText('3. Review reservation');
    expect(screen.getByText(/Server-quoted total/)).toHaveTextContent('Server-quoted total: ₹1,250.50');
  });
});

describe('available dates', () => {
  const slots = {ok: true as const, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]};
  const dates = () => within(screen.getByRole('group', {name: 'Date'}));

  it('asks for a service first, then shows only the dates the server lists', async () => {
    vi.mocked(availableDates).mockResolvedValue(open(['2099-02-05', '2099-02-07'], '2099-02-09'));
    render(<BookingWizard salon={salon} />);
    expect(screen.getByText('Choose a service to see free dates.')).toBeInTheDocument();
    expect(availableDates).not.toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await dates().findByRole('button', {name: /5 Feb/});
    expect(dates().getAllByRole('button')).toHaveLength(2);
    expect(screen.getByText('More dates open on Monday 9 February.')).toBeInTheDocument();
    expect(screen.queryByLabelText('Date', {selector: 'input'})).toBeNull();
    expect(vi.mocked(availableDates).mock.calls[0][0]).toEqual({salon_id: 'salon-1', service_ids: ['cut']});
  });

  it('says when new dates open if none is free, and only that none is free on 60 days', async () => {
    vi.mocked(availableDates).mockResolvedValueOnce(open([], '2099-02-09')).mockResolvedValue(open([]));
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    expect(await screen.findByText('No free dates right now. New dates open on Monday 9 February.')).toBeInTheDocument();
    expect(screen.getByText('Find available slots')).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/Colour/));
    expect(await screen.findByText('No free dates right now.')).toBeInTheDocument();
  });

  it('asks once for quick changes and ignores an answer to an older choice', async () => {
    let answerOld!: (value: ReturnType<typeof open>) => void;
    vi.mocked(availableDates).mockReturnValueOnce(new Promise(resolve => {answerOld = resolve;})).mockResolvedValue(open(['2099-02-07']));
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await waitFor(() => expect(availableDates).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByLabelText(/Colour/));
    fireEvent.change(screen.getByLabelText(/Stylist/), {target: {value: 'sty-1'}});
    await dates().findByRole('button', {name: /7 Feb/});
    await act(async () => answerOld(open(['2099-02-05'])));
    expect(screen.queryByRole('button', {name: /5 Feb/})).toBeNull();
    expect(availableDates).toHaveBeenCalledTimes(2);
  });

  it('drops a chosen date that the new choice does not have', async () => {
    vi.mocked(availableDates).mockResolvedValueOnce(open(['2099-02-05'])).mockResolvedValue(open(['2099-02-07']));
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    expect(screen.getByText('Find available slots')).toBeEnabled();
    fireEvent.click(screen.getByLabelText(/Colour/));
    await dates().findByRole('button', {name: /7 Feb/});
    expect(screen.getByText(/5 Feb is no longer free/)).toBeInTheDocument();
    expect(screen.getByText('Find available slots')).toBeDisabled();
  });

  it('reloads the dates when a time was taken, and removes its times if the date is now full', async () => {
    vi.mocked(availability).mockResolvedValue(slots);
    vi.mocked(availableDates).mockResolvedValueOnce(open(['2099-02-05'])).mockResolvedValue(open(['2099-02-07']));
    vi.mocked(createHold).mockResolvedValue({ok: false, error: 'taken', status: 409} as never);
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await dates().findByRole('button', {name: /7 Feb/});
    expect(screen.getByText('taken')).toBeInTheDocument();
    expect(screen.queryByRole('radio')).toBeNull();
  });

  it('offers a retry when the dates cannot be loaded', async () => {
    vi.mocked(availableDates).mockRejectedValueOnce(new Error('offline')).mockResolvedValue(open(['2099-02-05']));
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    fireEvent.click(await screen.findByRole('button', {name: 'Try again'}));
    expect(await dates().findByRole('button', {name: /5 Feb/})).toBeInTheDocument();
  });

  it('reloads the dates when the customer comes back to the page', async () => {
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await dates().findByRole('button', {name: /5 Feb/});
    fireEvent(document, new Event('visibilitychange'));
    await waitFor(() => expect(availableDates).toHaveBeenCalledTimes(2));
  });
});

describe('double presses', () => {
  const twice = (name: string) => act(async () => {
    const button = screen.getByText(name);
    button.click();
    button.click();
  });

  it('send one request for each step', async () => {
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]});
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 500, currency: 'INR'}});
    vi.mocked(confirmHold).mockResolvedValue({ok: true, data: current});
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    await twice('Find available slots');
    expect(availability).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('radio'));
    await twice('Reserve temporarily');
    expect(createHold).toHaveBeenCalledTimes(1);
    await twice('Confirm appointment');
    expect(confirmHold).toHaveBeenCalledTimes(1);
  });

  it('release a hold once', async () => {
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'}]});
    vi.mocked(createHold).mockResolvedValue({ok: true, data: {id: 'h1', expires_at: '2099-02-05T10:02:00+05:30', total: 500, currency: 'INR'}});
    vi.mocked(releaseHold).mockResolvedValue({ok: true, data: {released: true}});
    render(<BookingWizard salon={salon} />);
    fireEvent.click(screen.getByLabelText(/Haircut/));
    await pickDate();
    await twice('Find available slots');
    fireEvent.click(screen.getByRole('radio'));
    await twice('Reserve temporarily');
    await twice('Release / restart');
    expect(releaseHold).toHaveBeenCalledTimes(1);
  });
});
