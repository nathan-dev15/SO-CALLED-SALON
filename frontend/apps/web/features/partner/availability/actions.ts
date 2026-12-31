'use server';
import {z} from 'zod';
import {getSession} from '../../../lib/session';
import {authorize} from '../../management/repository';
import {addDays} from '../calendar/dates';
import {
  addedResponse, blockResponse, checkResponse, hoursResponse, previewResponse, removedResponse, rulesResponse, settingsResponse,
  toAppointment, toBlockWire, toPeriods, toWire,
  type BlockResult, type CheckResult, type Failure, type HoursResult, type LeaveResult, type LoadResult, type PreviewResult, type SaveResult, type SettingsResult,
} from './model';
import {readAvailability, send, SIGNED_OUT} from './repository';
import {INTERVALS, MAX_LEAVE_DAYS, MAX_PERIODS, MAX_REASON, NOTICES} from './schedule';

// Every argument is whatever the caller sent.
const guid = z.guid();
const date = z.iso.date();
const minute = z.number().int().min(0).max(1440);
const revision = z.union([z.string().max(200), z.number()]);
const period = z.object({start: minute, end: minute}).refine((p) => p.start < p.end);
const apart = (periods: {start: number; end: number}[]) =>
  [...periods].sort((a, b) => a.start - b.start).every((p, i, all) => i === 0 || all[i - 1]!.end <= p.start);
const unique = (values: string[]) => new Set(values).size === values.length;
const hours = z.array(z.object({weekday: z.number().int().min(1).max(7), start: minute, end: minute}).refine((r) => r.start < r.end))
  .max(28)
  .refine((week) => [1, 2, 3, 4, 5, 6, 7].every((day) => {
    const periods = week.filter((r) => r.weekday === day);
    return periods.length <= MAX_PERIODS && apart(periods);
  }))
  .nullable();
const dayHours = z.array(period).min(1).max(MAX_PERIODS).refine(apart).nullable();
const dates = z.array(date).min(1).max(31).refine(unique);
const within = ({from, to}: {from: string; to: string}) => from <= to && to <= addDays(from, MAX_LEAVE_DAYS - 1);
const leave = z.object({from: date, to: date}).refine(within);
const block = z.object({from: date, to: date, start: minute, end: minute}).refine((b) => within(b) && b.start < b.end);
const leaveDays = z.array(date).min(1).max(MAX_LEAVE_DAYS).refine(unique);
/** Left out, the stored slot interval stays. */
const interval = z.number().refine((n) => INTERVALS.includes(n)).optional();
const reason = z.string().trim().max(MAX_REASON).refine((text) => !text.includes('\0'));
const rules = z.object({
  interval: interval.unwrap(),
  notice: z.number().refine((n) => NOTICES.includes(n)),
  accepts: z.boolean(),
  excluded: z.array(guid).max(500).refine(unique),
});
const salonChange = z.strictObject({stylistsCanEdit: z.boolean().optional(), advanceWeeks: z.number().int().min(1).max(4).nullable().optional()})
  .refine((c) => c.stylistsCanEdit !== undefined || c.advanceWeeks !== undefined);
const proposal = z.union([z.object({hours}), z.object({leave: z.union([leave.strict(), z.object({dates: leaveDays}).strict()])}), z.object({dateHours: z.object({dates, hours: dayHours})}), z.object({block})]);
const invalid: Failure = {ok: false, status: 422, message: 'Invalid request.'};

/** The owner's token, or `null` when the sign-in has expired. */
async function owner(write = false): Promise<string | null> {
  // `authorize` answers "not found" to an expired sign-in too, which would replace the form and lose what was typed.
  if (!(await getSession())) return null;
  return (await authorize('TENANT_ADMIN', 'availability', write)).token;
}

export async function loadAvailability(from: unknown): Promise<LoadResult> {
  const token = await owner();
  if (!token) return SIGNED_OUT;
  const day = date.safeParse(from);
  return day.success ? readAvailability(token, day.data) : invalid;
}

const withInterval = (minutes: number | undefined) => (minutes === undefined ? {} : {slot_interval_minutes: minutes});
const savedHours = ({rules_version: rulesVersion, ...rest}: z.infer<typeof hoursResponse>): HoursResult => ({ok: true, ...rest, rulesVersion});

export async function saveHours(id: unknown, version: unknown, week: unknown, slots?: unknown): Promise<HoursResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, version: revision, week: hours, slots: interval}).safeParse({id, version, week, slots});
  if (!input.success) return invalid;
  const sent = await send(token, hoursResponse, 'PUT', `/${input.data.id}/hours`, {version: input.data.version, hours: toWire(input.data.week), ...withInterval(input.data.slots)});
  return sent.ok ? savedHours(sent.data) : sent;
}

export async function addLeave(id: unknown, from: unknown, to: unknown, note: unknown): Promise<LeaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, days: leave, reason}).safeParse({id, days: {from, to}, reason: note});
  if (!input.success) return invalid;
  const sent = await send(token, addedResponse, 'POST', `/${input.data.id}/leave`, {...input.data.days, reason: input.data.reason});
  return sent.ok ? {ok: true, count: sent.data.added} : sent;
}

export async function addLeaveDates(id: unknown, dates: unknown, note: unknown): Promise<LeaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, dates: leaveDays, reason}).safeParse({id, dates, reason: note});
  if (!input.success) return invalid;
  const sent = await send(token, addedResponse, 'POST', `/${input.data.id}/leave`, {dates: input.data.dates, reason: input.data.reason});
  return sent.ok ? {ok: true, count: sent.data.added} : sent;
}

export async function removeLeave(id: unknown, from: unknown, to: unknown): Promise<LeaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, days: leave}).safeParse({id, days: {from, to}});
  if (!input.success) return invalid;
  const sent = await send(token, removedResponse, 'DELETE', `/${input.data.id}/leave`, undefined, input.data.days);
  return sent.ok ? {ok: true, count: sent.data.removed} : sent;
}

export async function checkChange(id: unknown, change: unknown): Promise<CheckResult> {
  const token = await owner();
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, change: proposal}).safeParse({id, change});
  if (!input.success) return invalid;
  const {change: asked} = input.data;
  const body = 'hours' in asked ? {hours: toWire(asked.hours)}
    : 'dateHours' in asked ? {date_hours: {dates: asked.dateHours.dates, hours: toPeriods(asked.dateHours.hours)}}
    : 'block' in asked ? {block: toBlockWire(asked.block)}
    : asked;
  const sent = await send(token, checkResponse, 'POST', `/${input.data.id}/check`, body);
  return sent.ok ? {ok: true, conflicts: sent.data.conflicts.map(toAppointment)} : sent;
}

export async function previewSlots(id: unknown, day: unknown, serviceId: unknown, week?: unknown): Promise<PreviewResult> {
  const token = await owner();
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, day: date, service: guid, week: hours.optional()}).safeParse({id, day, service: serviceId, week});
  if (!input.success) return invalid;
  const {data} = input;
  const sent = await send(token, previewResponse, 'POST', `/${data.id}/preview`, {
    date: data.day, service_id: data.service, ...(data.week === undefined ? {} : {hours: toWire(data.week)}),
  });
  return sent.ok
    ? {ok: true, slots: sent.data.slots.map((s) => ({start: s.start_minute, reason: s.reason})), closedReason: sent.data.closed_reason}
    : sent;
}

export async function saveDateHours(id: unknown, current: unknown, days: unknown, periods: unknown, slots?: unknown): Promise<HoursResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, version: revision, days: dates, periods: dayHours, slots: interval}).safeParse({id, version: current, days, periods, slots});
  if (!input.success) return invalid;
  const sent = await send(token, hoursResponse, 'PUT', `/${input.data.id}/date-hours`, {version: input.data.version, dates: input.data.days, hours: toPeriods(input.data.periods), ...withInterval(input.data.slots)});
  return sent.ok ? savedHours(sent.data) : sent;
}

export async function addBlock(id: unknown, span: unknown, note: unknown): Promise<BlockResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, span: block, reason}).safeParse({id, span, reason: note});
  if (!input.success) return invalid;
  const sent = await send(token, blockResponse, 'POST', `/${input.data.id}/blocks`, {...toBlockWire(input.data.span), reason: input.data.reason});
  return sent.ok ? {ok: true, count: sent.data.added, groupId: sent.data.group_id ?? null} : sent;
}

export async function removeBlock(id: unknown, groupId: unknown): Promise<LeaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, group: guid}).safeParse({id, group: groupId});
  if (!input.success) return invalid;
  const sent = await send(token, removedResponse, 'DELETE', `/${input.data.id}/blocks/${input.data.group}`);
  return sent.ok ? {ok: true, count: sent.data.removed} : sent;
}

export async function saveRules(id: unknown, current: unknown, chosen: unknown): Promise<SaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: guid, version: revision, rules}).safeParse({id, version: current, rules: chosen});
  if (!input.success) return invalid;
  const {rules: next} = input.data;
  const sent = await send(token, rulesResponse, 'PUT', `/${input.data.id}/rules`, {
    version: input.data.version, slot_interval_minutes: next.interval, advance_notice_minutes: next.notice,
    accepts_bookings: next.accepts, excluded_service_ids: next.excluded,
  });
  return sent.ok ? {ok: true, ...sent.data} : sent;
}

export async function saveSettings(change: unknown): Promise<SettingsResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = salonChange.safeParse(change);
  if (!input.success) return invalid;
  const {stylistsCanEdit, advanceWeeks} = input.data;
  const sent = await send(token, settingsResponse, 'PUT', '/settings', {
    ...(stylistsCanEdit === undefined ? {} : {stylists_can_edit: stylistsCanEdit}),
    ...(advanceWeeks === undefined ? {} : {advance_booking_weeks: advanceWeeks}),
  });
  return sent.ok ? {ok: true, ...sent.data} : sent;
}
