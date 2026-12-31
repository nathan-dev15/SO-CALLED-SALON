import {z} from 'zod';
import {shortDate} from '../partner/availability/schedule';
import {formatTime, toSalonTime} from '../partner/calendar/dates';

/** The refusal of a change to opening hours or holidays that would leave confirmed appointments without a place. */
const clash = z.object({
  error: z.object({
    code: z.literal('booking_conflict'),
    conflicts: z.array(z.object({
      customer_name: z.string(),
      stylist_name: z.string(),
      starts_at: z.iso.datetime({offset: true}),
      ends_at: z.iso.datetime({offset: true}),
    })).min(1),
    total: z.number().int().nonnegative(),
  }),
});

/** The bookings in the way, one to a line, or `null` when the answer is not such a refusal. */
export function clashMessage(body: unknown): string | null {
  const parsed = clash.safeParse(body);
  if (!parsed.success) return null;
  const {conflicts, total} = parsed.data.error;
  const lines = conflicts.map((booking) => {
    const starts = toSalonTime(booking.starts_at);
    return `${booking.customer_name} with ${booking.stylist_name}, ${shortDate(starts.date)}, ${formatTime(starts.minutes)} to ${formatTime(toSalonTime(booking.ends_at).minutes)}`;
  });
  const more = total - conflicts.length;
  return ['Nothing was saved. Reschedule or cancel these bookings first.', ...lines, ...(more > 0 ? [`and ${more} more`] : [])].join('\n');
}
