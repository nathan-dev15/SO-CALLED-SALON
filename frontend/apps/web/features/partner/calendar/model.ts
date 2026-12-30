import {z} from 'zod';
import {toSalonTime, type DateKey} from './dates';

/** The answer of `GET /api/v1/partner/calendar-board`, and the shape the screen reads it in. */
const id = z.string().min(1);
const instant = z.iso.datetime({offset: true});
const minute = z.number().int().min(0).max(1440);
const STATUS = {confirmed: 'Confirmed', completed: 'Completed', no_show: 'No show'} as const;

export const boardResponse = z.object({
  salon_name: z.string(),
  branches: z.array(z.object({id, name: z.string()})),
  stylists: z.array(z.object({id, name: z.string(), specialty: z.string(), branch_ids: z.array(id)})),
  bookings: z.array(z.object({
    id, stylist_id: id, branch_id: id, customer_name: z.string(), services: z.array(z.string()),
    starts_at: instant, ends_at: instant, total: z.string().regex(/^\d+(\.\d+)?$/), status: z.enum(['confirmed', 'completed', 'no_show']),
  })),
  leave: z.array(z.object({stylist_id: id, date: z.iso.date()})),
  closures: z.array(z.object({date: z.iso.date(), name: z.string()})),
  later: z.array(z.object({stylist_id: id, branch_id: id, date: z.iso.date()})).default([]),
  working_hours: z.array(z.object({weekday: z.number().int().min(1).max(7), start_minute: minute, end_minute: minute})),
});

export type Branch = {id: string; name: string};
export type Stylist = {id: string; name: string; specialty: string; branchIds: string[]};
export type Booking = {
  id: string; stylistId: string; branchId: string; customer: string; service: string;
  date: DateKey;
  /** Minutes after midnight, salon local time. */
  start: number;
  end: number;
  total: string;
  status: (typeof STATUS)[keyof typeof STATUS];
};
export type OpeningHours = {weekday: number; start: number; end: number};
export type Board = {
  salonName: string;
  branches: Branch[];
  stylists: Stylist[];
  bookings: Booking[];
  leave: {stylistId: string; date: DateKey}[];
  closures: {date: DateKey; name: string}[];
  hours: OpeningHours[];
  /** The first booking after the loaded dates, for each stylist and branch. */
  later: {stylistId: string; branchId: string; date: DateKey}[];
};

/** The dates a board was asked for, and "today" in the salon. */
export type Loaded = {board: Board; from: DateKey; to: DateKey; today: DateKey};
export type Failure = {message: string; signIn?: boolean};
export type BoardResult = ({ok: true} & Loaded) | ({ok: false} & Failure);

export function toBoard(data: z.infer<typeof boardResponse>): Board {
  return {
    salonName: data.salon_name,
    branches: data.branches,
    stylists: data.stylists.map(({branch_ids, ...stylist}) => ({...stylist, branchIds: branch_ids})),
    bookings: data.bookings.map((booking) => {
      const starts = toSalonTime(booking.starts_at);
      return {
        id: booking.id,
        stylistId: booking.stylist_id,
        branchId: booking.branch_id,
        customer: booking.customer_name,
        service: booking.services.join(' + '),
        date: starts.date,
        start: starts.minutes,
        // By length, so a booking that ends after midnight does not end before it starts.
        end: starts.minutes + Math.round((Date.parse(booking.ends_at) - Date.parse(booking.starts_at)) / 60_000),
        total: booking.total,
        status: STATUS[booking.status],
      };
    }),
    leave: data.leave.map((leave) => ({stylistId: leave.stylist_id, date: leave.date})),
    closures: data.closures,
    later: data.later.map((entry) => ({stylistId: entry.stylist_id, branchId: entry.branch_id, date: entry.date})),
    hours: data.working_hours.map((range) => ({weekday: range.weekday, start: range.start_minute, end: range.end_minute})),
  };
}

/** No booking reference is stored, so the screen shows the start of the id. */
export const shortRef = (bookingId: string) => bookingId.slice(0, 8).toUpperCase();
export const rupees = (total: string) => `₹${total.replace(/\.00$/, '')}`;
