import {fireEvent, render, screen, waitFor} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import type {Salon} from '../marketplace/model';
import type {Appointment} from './model';
import {availability, confirmHold, createHold, releaseHold} from './actions';
import {BookingWizard} from './wizard';

vi.mock('./actions', () => ({availability: vi.fn(), createHold: vi.fn(), confirmHold: vi.fn(), releaseHold: vi.fn()}));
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

beforeEach(() => vi.clearAllMocks());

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
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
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
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText(/today's prices/);
  });

  it('blocks a slot that overlaps another appointment, but not the one being moved', async () => {
    const clash = {...other(1), start: '2099-02-05T10:00:00+05:30', end: '2099-02-05T10:30:00+05:30'};
    vi.mocked(availability).mockResolvedValue({ok: true, data: [{id: 'slot-1', start: '2099-02-05T10:15:00+05:30', end: '2099-02-05T10:45:00+05:30'}]});
    render(<BookingWizard salon={salon} rescheduleId="appt-1" current={current} appointments={[current, clash]} />);
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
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
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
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
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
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
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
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
    fireEvent.change(screen.getByLabelText('Date'), {target: {value: '2099-02-05'}});
    fireEvent.click(screen.getByText('Find available slots'));
    fireEvent.click(await screen.findByRole('radio'));
    fireEvent.click(screen.getByText('Reserve temporarily'));
    await screen.findByText('3. Review reservation');
    expect(screen.getByText(/Server-quoted total/)).toHaveTextContent('Server-quoted total: ₹1,250.50');
  });
});
