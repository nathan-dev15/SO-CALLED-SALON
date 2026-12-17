// Pure rules for the hold step of the booking wizard (BOOKING_API_PREP.md M7 to M9). The wizard calls these
// and holds no copy of the rules, so they are tested here without rendering it.

export const BOOKED_MESSAGE = 'This appointment is already booked. View it in your appointments.';
export const RELEASE_RETRY = 'Unable to release hold. Retry.';

/** What to do after a release call. `released: false` with time left means the hold was already confirmed (M8). */
export function releaseOutcome(released: boolean, secondsLeft: number): {clear: boolean; message: string; linkToAppointments: boolean} {
  if (released) return {clear: true, message: '', linkToAppointments: false};
  if (secondsLeft > 0) return {clear: true, message: BOOKED_MESSAGE, linkToAppointments: true};
  // Expired: the release finds nothing to release, and the customer may still have a booking if a confirm timed out (M7).
  return {clear: true, message: '', linkToAppointments: true};
}

/** The confirm button stays usable at 0 s: the server decides, so a confirm that timed out can be retried (M7). */
export const confirmDisabled = (busy: boolean) => busy;

/**
 * Whether a refused hold or confirm must be retried with a new request id (M9). A 409 can be a replay of a dead
 * hold, which a repeat with the same id would answer the same way. Network failures keep the id, so the retry is
 * the same request and cannot double-book.
 */
export const dropRequestKey = (status?: number) => status === 409 || status === 422;
