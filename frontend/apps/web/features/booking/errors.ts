// Customer-facing text for backend refusals (BOOKING_API_PREP.md 1, M5). The backend sends
// {"error": {"code", "message", "request_id"}}; the code decides the text, never the backend's own message.
const BY_CODE: Record<string, string> = {
  slot_unavailable: 'That time was just taken. Choose another time.',
  hold_expired: 'Your reservation expired. Find available slots again.',
  hold_not_active: 'This reservation is no longer active. Find available slots again.',
  salon_not_bookable: 'This salon is not taking bookings right now.',
  own_booking_overlap: 'You already have a booking that overlaps this time.',
  request_id_reused: 'That request could not be repeated. Choose the time again.',
  cancel_window_closed: 'It is too late to cancel online. Please contact the salon.',
  not_cancellable: 'This appointment can no longer be cancelled.',
  reschedule_not_allowed: 'This appointment can no longer be rescheduled.',
  email_change_not_supported: 'Your email address cannot be changed.',
};

/** Shown when a code is unknown, by status. 409 keeps the older wording. */
const BY_STATUS: Record<number, string> = {
  401: 'Your session has ended. Sign in again.',
  403: 'You are not allowed to do that.',
  404: 'We could not find that. It may have been removed.',
  409: 'Availability changed. Refresh and try again.',
  422: 'Those details were not accepted. Check them and try again.',
};

export const GENERIC = 'Request could not be completed.';
const TOO_MANY = 'Too many requests. Wait a moment and try again.';

export function bookingMessage(status: number, code?: string, retryAfter?: number): string {
  if (code && Object.hasOwn(BY_CODE, code)) return BY_CODE[code]!;
  if (status === 429) {
    if (!retryAfter || retryAfter < 1 || retryAfter > 3600) return TOO_MANY;
    return `Too many requests. Try again in ${retryAfter < 60 ? `${retryAfter} seconds` : `${Math.ceil(retryAfter / 60)} minutes`}.`;
  }
  return BY_STATUS[status] ?? GENERIC;
}

/** Reads the refusal of a failed response. The body is untrusted: only a short lower-case code is kept. */
export async function refusal(response: Response) {
  const body = await response.json().catch(() => null);
  const raw = body?.error?.code;
  const code = typeof raw === 'string' && /^[a-z_]{1,64}$/.test(raw) ? raw : undefined;
  const wait = Number(response.headers.get('Retry-After'));
  return {error: bookingMessage(response.status, code, Number.isFinite(wait) ? Math.floor(wait) : undefined), status: response.status, ...(code ? {code} : {})};
}
