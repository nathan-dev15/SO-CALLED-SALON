import 'server-only';

/**
 * Customer booking, sign-up and sign-in arrive in Phase 4. Until then they are hidden and their routes are
 * not found. Off unless the server sets BOOKING_ENABLED=true; business sign-in is not affected.
 */
export const bookingEnabled = () => process.env.BOOKING_ENABLED === 'true';
