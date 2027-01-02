import type {Offer, OfferService, OfferState, Step} from './types';

export const STATES: OfferState[] = ['Live', 'Scheduled', 'Paused', 'Blocked', 'Ended'];
export const STEPS: Step[] = [1, 2, 3, 4];

export function toMinutes(time: string): number {
  const [h, m] = time.split(':').map(Number);
  return (h || 0) * 60 + (m || 0);
}

function briefTime(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  const period = h < 12 ? 'am' : 'pm';
  const hour = h === 0 ? 12 : h > 12 ? h - 12 : h;
  return m === 0 ? `${hour}${period}` : `${hour}:${String(m).padStart(2, '0')}${period}`;
}

export const shortDay = (date: string) => {
  const d = new Date(date + 'T00:00:00');
  return d.toLocaleDateString('en-IN', {day: 'numeric', month: 'short'});
};

export const money = (amount: number) =>
  `₹${amount.toLocaleString('en-IN', {maximumFractionDigits: 2})}`;

export const daysUntil = (from: string, to: string) =>
  Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);

export const hoursText = (offer: Offer) =>
  [offer.from, offer.until].map((t) => (t ? briefTime(toMinutes(t)) : '')).join(' – ');

export const servicesOf = (offer: Offer, services: OfferService[]) =>
  services.filter((s) => offer.serviceIds.includes(s.id));

export const totalPrice = (services: OfferService[]) =>
  services.reduce((sum, s) => sum + s.price, 0);

export const totalMinutes = (services: OfferService[]) =>
  services.reduce((sum, s) => sum + s.minutes, 0);

export const windowLength = (offer: Offer) =>
  toMinutes(offer.until) - toMinutes(offer.from);

export function savingFor(offer: Offer, regular: number): number {
  const value = offer.value ?? 0;
  if (value <= 0) return 0;
  const saving =
    offer.kind === 'percent'
      ? Math.round(regular * value) / 100
      : offer.kind === 'amount'
        ? value
        : regular - value;
  return Math.max(0, Math.min(regular, saving));
}

export function headline({kind, value}: Offer): string {
  if (!value) return '–';
  return kind === 'percent'
    ? `${value}% off`
    : kind === 'amount'
      ? `${money(value)} off`
      : `Only ${money(value)}`;
}

export function stateOf(offer: Offer, today: string): OfferState {
  if (offer.blocked) return 'Blocked';
  if (offer.end < today) return 'Ended';
  if (!offer.active) return 'Paused';
  return offer.start > today ? 'Scheduled' : 'Live';
}

export function checkStep(offer: Offer, step: Step, regular: number): string | null {
  const value = offer.value ?? 0;
  switch (step) {
    case 1:
      return offer.serviceIds.length ? null : 'Choose at least one service.';
    case 2:
      if (!(value > 0))
        return offer.kind === 'set-price' ? 'Enter the offer price.' : 'Enter a discount above zero.';
      if (offer.kind === 'percent') return value > 100 ? "The percentage can't be more than 100." : null;
      if (value < regular) return null;
      return `${offer.kind === 'amount' ? 'The discount must be less than' : 'The offer price must be lower than'} the regular price of ${money(regular)}.`;
    case 3:
      if (!offer.start || !offer.end) return 'Choose the first and last day.';
      if (offer.end < offer.start) return 'The last day must be on or after the first day.';
      return toMinutes(offer.from) < toMinutes(offer.until)
        ? null
        : 'The offer hours must end after they start.';
    case 4:
      return offer.name.trim() ? null : 'Give the offer a name.';
  }
}

export function checkVisit(
  offer: Offer,
  visit: {date: string; time: string; stylistId: string},
  minutes: number,
  stylistName: string,
): string | null {
  const start = toMinutes(visit.time);
  const end = start + minutes;
  if (!visit.date || Number.isNaN(start)) return 'Choose a date and time.';
  if (visit.date < offer.start || visit.date > offer.end)
    return `This date is outside ${shortDay(offer.start)} to ${shortDay(offer.end)}.`;
  if (offer.stylistId && offer.stylistId !== visit.stylistId)
    return `The offer is only for ${stylistName}.`;
  if (start < toMinutes(offer.from))
    return `The visit starts before ${briefTime(toMinutes(offer.from))}.`;
  if (end > toMinutes(offer.until))
    return `The visit ends after ${briefTime(toMinutes(offer.until))}.`;
  return null;
}

export function canMeet(offer: Offer, other: Offer): boolean {
  return (
    other.start <= offer.end &&
    offer.start <= other.end &&
    toMinutes(other.from) < toMinutes(offer.until) &&
    toMinutes(offer.from) < toMinutes(other.until) &&
    (!other.stylistId || !offer.stylistId || other.stylistId === offer.stylistId) &&
    other.serviceIds.every((id) => offer.serviceIds.includes(id))
  );
}

export function addDays(date: string, days: number): string {
  const d = new Date(date + 'T00:00:00');
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}
