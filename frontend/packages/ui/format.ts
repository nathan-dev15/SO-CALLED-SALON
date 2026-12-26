/**
 * Money and dates for an en-IN product, in Indian digit grouping (₹3,00,000) and Asia/Kolkata.
 * Pure: no React, no DOM, so a server action, a route and a test can all call it.
 * Anything unreadable becomes an em dash rather than `NaN` or `Invalid Date` on a customer's screen.
 */
export const BLANK = '—';
const ist = {timeZone: 'Asia/Kolkata'} as const;
// Formatters are costly to build and are reused on every row of a table.
const currencies = new Map<string, Intl.NumberFormat>();
const currencyFormat = (currency: string, digits: 0 | 2) => {
  const key = `${currency}/${digits}`;
  const made = currencies.get(key) ?? new Intl.NumberFormat('en-IN', {style: 'currency', currency, minimumFractionDigits: digits, maximumFractionDigits: digits});
  currencies.set(key, made);
  return made;
};
const dateFormat = new Intl.DateTimeFormat('en-IN', {...ist, day: 'numeric', month: 'short', year: 'numeric'});
const dateTimeFormat = new Intl.DateTimeFormat('en-IN', {...ist, day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit'});
/** The backend sends UTC ISO-8601. A date-only string is read as UTC too, which is what the API means by it. */
const moment = (iso: string) => {const at = Date.parse(iso); return Number.isNaN(at) ? null : new Date(at);};

/** Whole amounts carry no paise, as in the prototype; a fractional one keeps both digits. */
export function money(amount: number, currency = 'INR'): string {
  if (!Number.isFinite(amount)) return BLANK;
  return currencyFormat(currency, Number.isInteger(amount) ? 0 : 2).format(amount);
}
/** `2026-12-25T18:45:00Z` → `26 Dec 2026` (Asia/Kolkata, so the day can differ from the UTC one). */
export function istDate(iso: string): string {const at = moment(iso); return at ? dateFormat.format(at) : BLANK;}
/** `2026-12-25T18:45:00Z` → `26 Dec 2026, 12:15 am` (Asia/Kolkata). */
export function istDateTime(iso: string): string {const at = moment(iso); return at ? dateTimeFormat.format(at) : BLANK;}

const TERM_MONTHS: Record<string, number> = {monthly: 1, quarterly: 3, half_yearly: 6, yearly: 12};
/** How many months a plan's `billing_interval` runs for; 0 when it is not one the API sends. */
export const termMonths = (interval: string): number => (Object.hasOwn(TERM_MONTHS, interval) ? TERM_MONTHS[interval]! : 0);
/** `half_yearly` → `6 months`. Anything unknown is shown as it came. */
export function termLabel(interval: string): string {
  const months = termMonths(interval);
  return months ? `${months} ${months === 1 ? 'month' : 'months'}` : interval;
}
