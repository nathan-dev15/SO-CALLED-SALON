import {formatPrice} from '../../lib/format';
import type {Appointment} from './model';

/** Booking rules from D-018 that the screens explain to the customer. */
export const MAX_UPCOMING = 5;
export const upcomingLimitMessage = `You already have ${MAX_UPCOMING} upcoming appointments, which is the most allowed. Cancel or complete one before booking another.`;
export const overlapMessage = 'This time overlaps another appointment you have booked. Choose a different time.';

/** Server error codes (BOOKING_API_PREP section 1) mapped to the rule messages above. */
export function ruleMessage(code?: string): string | undefined {
  if (code === 'own_booking_overlap') return overlapMessage;
  if (code === 'booking_limit_reached') return upcomingLimitMessage;
  return undefined;
}

/** The backend's appointment statuses (`confirmed`, `completed`, `cancelled`, `no_show`) as a customer should read them. */
const STATUS_LABELS: Record<string, string> = {confirmed: 'Confirmed', completed: 'Completed', cancelled: 'Cancelled', no_show: 'No-show'};
export const statusLabel = (status: string): string =>
  STATUS_LABELS[status] ?? status.replaceAll('_', ' ').replace(/^./, first => first.toUpperCase());

const active = (a: Appointment) => a.status === 'confirmed' || a.status === 'booked';

export function upcoming(list: Appointment[], now = Date.now()): Appointment[] {
  return list.filter(a => active(a) && Date.parse(a.start) > now);
}

/** Rule 4: a new booking is refused at the limit. A reschedule keeps the same appointment, so it is never counted twice. */
export const atUpcomingLimit = (list: Appointment[], now = Date.now()) => upcoming(list, now).length >= MAX_UPCOMING;

/** Rule 1: does a chosen slot overlap another upcoming appointment (not the one being rescheduled)? */
export function overlapsOther(list: Appointment[], slot: {start: string; end: string}, ignoreId?: string, now = Date.now()): boolean {
  const start = Date.parse(slot.start), end = Date.parse(slot.end);
  return upcoming(list, now).some(a => {
    if (a.id === ignoreId || !a.end) return false;
    return Date.parse(a.start) < end && start < Date.parse(a.end);
  });
}

export const sameServices = (a: string[], b: string[]) => a.length === b.length && a.every(x => b.includes(x));

/** The backend only identifies a booked service by name; this maps between its names and the salon catalogue's ids. */
type Catalogued = {id: string; name: string};
export const idsForNames = (names: string[], catalog: Catalogued[]): string[] =>
  names.map(name => catalog.find(c => c.name === name)?.id).filter((x): x is string => !!x);
export const namesForIds = (ids: string[], catalog: Catalogued[]): string[] =>
  ids.map(id => catalog.find(c => c.id === id)?.name).filter((x): x is string => !!x);

/** Rule 2 text: what price applies to the chosen services. `original` and `chosenNames` are both service names. */
export function priceNote(original: string[] | null | undefined, chosenNames: string[], previousTotal: number): string {
  const same = !!original && sameServices(original, chosenNames);
  return same
    ? `Same services as before, so your original price of ${formatPrice(previousTotal)} applies.`
    : 'You changed the services, so they are priced at today\'s prices.';
}
