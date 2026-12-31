import {z} from 'zod';
import {toSalonTime, type DateKey} from '../calendar/dates';
import type {Range, Span, TimeBlock} from './schedule';

/** The answers of `/api/v1/partner/availability`, and the shape the screen reads them in. */
const id = z.string().min(1);
const date = z.iso.date();
const instant = z.iso.datetime({offset: true});
const minute = z.number().int().min(0).max(1440);
const text = z.string().nullish().transform((value) => value ?? '');
const version = z.union([z.string(), z.number()]);
const range = z.object({weekday: z.number().int().min(1).max(7), start_minute: minute, end_minute: minute});
const period = {start_minute: minute, end_minute: minute};
const span = {id, customer_name: z.string(), starts_at: instant, ends_at: instant};

const bookingWindow = {weeks: z.number().int().min(1).max(4).nullable(), open_until: date, next_opening: date.nullable()};

export const availabilityResponse = z.object({
  today: date,
  now_minute: minute,
  salon_name: z.string(),
  branches: z.array(z.object({id, name: z.string()})),
  services: z.array(z.object({id, name: z.string(), duration_minutes: z.number().int().positive()})),
  salon_hours: z.array(range),
  stylists_can_edit: z.boolean(),
  advance_booking: z.object({...bookingWindow, choices: z.array(z.object(bookingWindow))}),
  closures: z.array(z.object({date, name: z.string()})),
  stylists: z.array(z.object({
    id, name: z.string(), specialty: text, branch_ids: z.array(id), own_hours: z.boolean(), version,
    hours: z.array(range), leave: z.array(z.object({date, reason: text})),
    date_hours: z.array(z.object({date, ...period})),
    blocks: z.array(z.object({group_id: id, date, ...period, reason: text})),
    rules: z.object({
      slot_interval_minutes: z.number().int().positive(), advance_notice_minutes: z.number().int().min(0),
      accepts_bookings: z.boolean(), excluded_service_ids: z.array(id), version,
    }),
  })),
  bookings: z.array(z.object({...span, stylist_id: id, status: z.string()})),
});
export const rulesResponse = z.object({version, changed: z.boolean()});
/** A save of hours may carry the slot interval, so it answers the rules' version too. */
export const hoursResponse = rulesResponse.extend({rules_version: version});
export const addedResponse = z.object({added: z.number().int()});
export const removedResponse = z.object({removed: z.number().int()});
export const blockResponse = z.object({added: z.number().int(), group_id: id.nullish()});
export const settingsResponse = z.object({changed: z.boolean()});
export const checkResponse = z.object({conflicts: z.array(z.object(span))});
export const previewResponse = z.object({
  slots: z.array(z.object({start_minute: minute, reason: z.enum(['past', 'too_soon', 'booked', 'break', 'blocked']).nullable()})),
  closed_reason: z.enum(['past', 'too_far', 'holiday', 'leave', 'closed', 'not_accepting', 'service_not_offered']).nullable(),
});

export type Version = z.infer<typeof version>;
export type Appointment = {id: string; customer: string; date: DateKey; start: number; end: number};
export type Rules = {interval: number; notice: number; accepts: boolean; excluded: string[]};
export type Stylist = {
  id: string; name: string; branchIds: string[]; ownHours: boolean; version: Version;
  hours: Range[]; leave: {date: DateKey; reason: string}[];
  dateHours: ({date: DateKey} & Span)[]; blocks: TimeBlock[]; rules: Rules & {version: Version};
};
/** How far ahead customers can book: `weeks` of `null` is 60 days. Worked out by the server. */
export type BookingWindow = {weeks: number | null; openUntil: DateKey; nextOpening: DateKey | null};
/** What is changed for the whole salon. */
export type SalonChange = {stylistsCanEdit?: boolean; advanceWeeks?: number | null};
export type Data = {
  advanceBooking: BookingWindow & {choices: BookingWindow[]};
  today: DateKey;
  nowMinute: number;
  salonName: string;
  branches: {id: string; name: string}[];
  services: {id: string; name: string; minutes: number}[];
  salonHours: Range[];
  stylistsCanEdit: boolean;
  closures: {date: DateKey; name: string}[];
  stylists: Stylist[];
  bookings: (Appointment & {stylistId: string})[];
};

export type Failure = {ok: false; message: string; signIn?: boolean; status?: number; code?: string};
export type Loaded = {data: Data; from: DateKey; to: DateKey};
export type LoadResult = ({ok: true} & Loaded) | Failure;
export type SaveResult = {ok: true; version: Version; changed: boolean} | Failure;
export type HoursResult = {ok: true; version: Version; changed: boolean; rulesVersion: Version} | Failure;
export type LeaveResult = {ok: true; count: number} | Failure;
export type BlockResult = {ok: true; count: number; groupId: string | null} | Failure;
export type SettingsResult = {ok: true; changed: boolean} | Failure;
export type CheckResult = {ok: true; conflicts: Appointment[]} | Failure;
export type ClosedReason = z.infer<typeof previewResponse>['closed_reason'];
export type Slot = {start: number; reason: z.infer<typeof previewResponse>['slots'][number]['reason']};
export type PreviewResult = {ok: true; slots: Slot[]; closedReason: ClosedReason} | Failure;
export type BlockSpan = {from: DateKey; to: DateKey} & Span;
/** Full-day leave: every day from one to another, or the chosen dates. */
export type LeaveDays = {from: DateKey; to: DateKey} | {dates: DateKey[]};
/** What to check: weekly hours (`null`: the salon's), leave, the hours of some dates (`null`: weekly), or a block. */
export type Proposal =
  | {hours: Range[] | null}
  | {leave: LeaveDays}
  | {dateHours: {dates: DateKey[]; hours: Span[] | null}}
  | {block: BlockSpan};

const toRange = (r: z.infer<typeof range>): Range => ({weekday: r.weekday, start: r.start_minute, end: r.end_minute});
export const toWire = (hours: Range[] | null) => hours && hours.map((r) => ({weekday: r.weekday, start_minute: r.start, end_minute: r.end}));
export const toPeriods = (hours: Span[] | null) => hours && hours.map((s) => ({start_minute: s.start, end_minute: s.end}));
export const toBlockWire = (b: BlockSpan) => ({from: b.from, to: b.to, start_minute: b.start, end_minute: b.end});

export function toAppointment(row: {id: string; customer_name: string; starts_at: string; ends_at: string}): Appointment {
  const starts = toSalonTime(row.starts_at);
  // By length, so one that ends after midnight does not end before it starts.
  const length = Math.round((Date.parse(row.ends_at) - Date.parse(row.starts_at)) / 60_000);
  return {id: row.id, customer: row.customer_name, date: starts.date, start: starts.minutes, end: starts.minutes + length};
}

const toWindow = (w: {weeks: number | null; open_until: string; next_opening: string | null}): BookingWindow =>
  ({weeks: w.weeks, openUntil: w.open_until, nextOpening: w.next_opening});

export function toData(body: z.infer<typeof availabilityResponse>): Data {
  return {
    today: body.today,
    nowMinute: body.now_minute,
    salonName: body.salon_name,
    branches: body.branches,
    services: body.services.map((s) => ({id: s.id, name: s.name, minutes: s.duration_minutes})),
    salonHours: body.salon_hours.map(toRange),
    stylistsCanEdit: body.stylists_can_edit,
    advanceBooking: {...toWindow(body.advance_booking), choices: body.advance_booking.choices.map(toWindow)},
    closures: body.closures,
    stylists: body.stylists.map((s) => ({
      id: s.id, name: s.name, branchIds: s.branch_ids, ownHours: s.own_hours, version: s.version, hours: s.hours.map(toRange), leave: s.leave,
      dateHours: s.date_hours.map((h) => ({date: h.date, start: h.start_minute, end: h.end_minute})),
      blocks: s.blocks.map((b) => ({groupId: b.group_id, date: b.date, start: b.start_minute, end: b.end_minute, reason: b.reason})),
      rules: {
        interval: s.rules.slot_interval_minutes, notice: s.rules.advance_notice_minutes, accepts: s.rules.accepts_bookings,
        excluded: s.rules.excluded_service_ids, version: s.rules.version,
      },
    })),
    bookings: body.bookings.map((b) => ({...toAppointment(b), stylistId: b.stylist_id})),
  };
}
