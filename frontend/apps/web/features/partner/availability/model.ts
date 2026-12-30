import {z} from 'zod';
import {toSalonTime, type DateKey} from '../calendar/dates';
import type {Range} from './schedule';

/** The answers of `/api/v1/partner/availability`, and the shape the screen reads them in. */
const id = z.string().min(1);
const date = z.iso.date();
const instant = z.iso.datetime({offset: true});
const minute = z.number().int().min(0).max(1440);
const text = z.string().nullish().transform((value) => value ?? '');
const version = z.union([z.string(), z.number()]);
const range = z.object({weekday: z.number().int().min(1).max(7), start_minute: minute, end_minute: minute});
const span = {id, customer_name: z.string(), starts_at: instant, ends_at: instant};

export const availabilityResponse = z.object({
  today: date,
  now_minute: minute,
  salon_name: z.string(),
  branches: z.array(z.object({id, name: z.string()})),
  services: z.array(z.object({id, name: z.string(), duration_minutes: z.number().int().positive()})),
  salon_hours: z.array(range),
  closures: z.array(z.object({date, name: z.string()})),
  stylists: z.array(z.object({
    id, name: z.string(), specialty: text, branch_ids: z.array(id), own_hours: z.boolean(), version,
    hours: z.array(range), leave: z.array(z.object({date, reason: text})),
  })),
  bookings: z.array(z.object({...span, stylist_id: id, status: z.string()})),
});
export const hoursResponse = z.object({version, changed: z.boolean()});
export const addedResponse = z.object({added: z.number().int()});
export const removedResponse = z.object({removed: z.number().int()});
export const checkResponse = z.object({conflicts: z.array(z.object(span))});
export const previewResponse = z.object({
  slots: z.array(z.object({start_minute: minute, reason: z.enum(['past', 'too_soon', 'booked', 'break']).nullable()})),
  closed_reason: z.enum(['past', 'too_far', 'holiday', 'leave', 'closed']).nullable(),
});

export type Version = z.infer<typeof version>;
export type Appointment = {id: string; customer: string; date: DateKey; start: number; end: number};
export type Stylist = {
  id: string; name: string; branchIds: string[]; ownHours: boolean; version: Version;
  hours: Range[]; leave: {date: DateKey; reason: string}[];
};
export type Data = {
  today: DateKey;
  nowMinute: number;
  salonName: string;
  branches: {id: string; name: string}[];
  services: {id: string; name: string; minutes: number}[];
  salonHours: Range[];
  closures: {date: DateKey; name: string}[];
  stylists: Stylist[];
  bookings: (Appointment & {stylistId: string})[];
};

export type Failure = {ok: false; message: string; signIn?: boolean; status?: number};
export type Loaded = {data: Data; from: DateKey; to: DateKey};
export type LoadResult = ({ok: true} & Loaded) | Failure;
export type SaveResult = {ok: true; version: Version; changed: boolean} | Failure;
export type LeaveResult = {ok: true; count: number} | Failure;
export type CheckResult = {ok: true; conflicts: Appointment[]} | Failure;
export type ClosedReason = z.infer<typeof previewResponse>['closed_reason'];
export type Slot = {start: number; reason: z.infer<typeof previewResponse>['slots'][number]['reason']};
export type PreviewResult = {ok: true; slots: Slot[]; closedReason: ClosedReason} | Failure;
/** What to check: new weekly hours (`null`: the salon's), or new leave. */
export type Proposal = {hours: Range[] | null} | {leave: {from: DateKey; to: DateKey}};

const toRange = (r: z.infer<typeof range>): Range => ({weekday: r.weekday, start: r.start_minute, end: r.end_minute});
export const toWire = (hours: Range[] | null) => hours && hours.map((r) => ({weekday: r.weekday, start_minute: r.start, end_minute: r.end}));

export function toAppointment(row: {id: string; customer_name: string; starts_at: string; ends_at: string}): Appointment {
  const starts = toSalonTime(row.starts_at);
  // By length, so one that ends after midnight does not end before it starts.
  const length = Math.round((Date.parse(row.ends_at) - Date.parse(row.starts_at)) / 60_000);
  return {id: row.id, customer: row.customer_name, date: starts.date, start: starts.minutes, end: starts.minutes + length};
}

export function toData(body: z.infer<typeof availabilityResponse>): Data {
  return {
    today: body.today,
    nowMinute: body.now_minute,
    salonName: body.salon_name,
    branches: body.branches,
    services: body.services.map((s) => ({id: s.id, name: s.name, minutes: s.duration_minutes})),
    salonHours: body.salon_hours.map(toRange),
    closures: body.closures,
    stylists: body.stylists.map((s) => ({
      id: s.id, name: s.name, branchIds: s.branch_ids, ownHours: s.own_hours, version: s.version, hours: s.hours.map(toRange), leave: s.leave,
    })),
    bookings: body.bookings.map((b) => ({...toAppointment(b), stylistId: b.stylist_id})),
  };
}
