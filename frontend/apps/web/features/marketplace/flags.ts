import 'server-only';

/**
 * Customer booking, sign-up and sign-in (Phase 4) are on only while the server sets BOOKING_ENABLED=true.
 * Otherwise they are hidden and their routes are not found. Business sign-in is not affected.
 */
export const bookingEnabled = () => process.env.BOOKING_ENABLED === 'true';
