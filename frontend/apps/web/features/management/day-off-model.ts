import {z} from 'zod';

/** Contract: docs/sprints/sprint-04/DAY_OFF_API.md. Pure code, shared by the server and the browser. */
export const NOTE_MAX = 120;
export const MAX_DAYS_AHEAD = 366;

export const dayOffRow = z.object({
  id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),
  date: z.iso.date(),
  note: z.string().nullable().transform(note => note ?? '').pipe(z.string().max(NOTE_MAX)),
});
export const dayOffList = z.object({rows: z.array(dayOffRow)});
export type DayOff = z.infer<typeof dayOffRow>;

/** Who is looking: the stylist at their own days, or the owner at one stylist's. */
export type Scope = {kind: 'self'} | {kind: 'stylist'; stylistId: string};
export type Outcome = {ok: boolean; message: string};

export type Failure =
  | {kind: 'has_bookings'; count: number | null}
  | {kind: 'exists'}
  | {kind: 'conflict'}
  | {kind: 'invalid'}
  | {kind: 'not_found'}
  | {kind: 'forbidden'}
  | {kind: 'editing_off'}
  | {kind: 'session'}
  | {kind: 'rate_limited'}
  | {kind: 'unavailable'};

const errorBody = z.object({error: z.object({code: z.string().optional(), upcoming_bookings: z.number().int().nonnegative().optional()})});

/** The failure for an HTTP status and the (possibly absent or malformed) JSON body. */
export function failureFor(status: number, body: unknown): Failure {
  const parsed = errorBody.safeParse(body);
  const code = parsed.success ? parsed.data.error.code : undefined;
  if (status === 409) {
    if (code === 'day_off_has_bookings') return {kind: 'has_bookings', count: parsed.success ? (parsed.data.error.upcoming_bookings ?? null) : null};
    if (code === 'day_off_exists') return {kind: 'exists'};
    return {kind: 'conflict'};
  }
  if (status === 400 || status === 422) return {kind: 'invalid'};
  if (status === 401) return {kind: 'session'};
  if (status === 403) return {kind: code === EDITING_OFF_CODE ? 'editing_off' : 'forbidden'};
  if (status === 404) return {kind: 'not_found'};
  if (status === 429) return {kind: 'rate_limited'};
  return {kind: 'unavailable'};
}

/** The owner can switch off stylists' editing; their writes are then refused with this code. */
export const EDITING_OFF_CODE = 'stylist_editing_off';
export const EDITING_OFF = 'Your salon owner has switched off editing, so this was not saved. Ask the owner to make the change.';

/** The text shown to the person; the backend's own text is never shown. */
export function messageFor(failure: Failure, owner: boolean): string {
  switch (failure.kind) {
    case 'has_bookings': {
      const n = failure.count;
      const bookings = n === null ? 'upcoming bookings' : n === 1 ? '1 upcoming booking' : `${n} upcoming bookings`;
      return `This day has ${bookings}, so it cannot be a day off. ${owner ? 'Cancel or move them first, then add the day off.' : 'Ask the salon owner to cancel or move them, then add the day off.'}`;
    }
    case 'exists': return 'A day off is already saved for this date.';
    case 'conflict': return 'This conflicts with a saved day off. Reload the page.';
    case 'invalid': return 'The server did not accept this date. Choose today or a later date.';
    case 'not_found': return 'This day off no longer exists. Reload the page.';
    case 'forbidden': return 'You do not have permission to change days off.';
    case 'editing_off': return EDITING_OFF;
    case 'session': return 'Your session has ended. Sign in again.';
    case 'rate_limited': return 'Too many requests. Wait a moment and try again.';
    case 'unavailable': return 'Service unavailable.';
  }
}

export function todayIST(now = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'}).format(now);
}

export function addDays(date: string, days: number): string {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Checks what the person typed. `date` must be today or later in India time, and within a year. */
export function validateDayOff(date: unknown, note: unknown, now = new Date()): {ok: true; value: {date: string; note: string}} | {ok: false; message: string} {
  if (typeof date !== 'string' || !z.iso.date().safeParse(date).success) return {ok: false, message: 'Choose a date.'};
  const today = todayIST(now);
  if (date < today) return {ok: false, message: 'Choose today or a later date.'};
  if (date > addDays(today, MAX_DAYS_AHEAD)) return {ok: false, message: 'Choose a date within the next year.'};
  const text = typeof note === 'string' ? note.trim() : '';
  if ([...text].length > NOTE_MAX) return {ok: false, message: `The note can have at most ${NOTE_MAX} characters.`};
  return {ok: true, value: {date, note: text}};
}

/** "Thu, 14 Jan 2027". The date is read as UTC and shown as UTC, so no time zone can move it. */
export function formatDate(date: string): string {
  const d = new Date(`${date}T00:00:00Z`);
  // Written out, because the punctuation of Intl output differs between ICU versions.
  return `${WEEKDAYS[d.getUTCDay()]}, ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
