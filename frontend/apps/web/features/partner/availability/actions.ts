'use server';
import {z} from 'zod';
import {getSession} from '../../../lib/session';
import {authorize} from '../../management/repository';
import {addDays} from '../calendar/dates';
import {addedResponse, checkResponse, hoursResponse, previewResponse, removedResponse, toAppointment, toWire, type CheckResult, type Failure, type LeaveResult, type LoadResult, type PreviewResult, type SaveResult} from './model';
import {readAvailability, send, SIGNED_OUT} from './repository';
import {MAX_LEAVE_DAYS} from './schedule';

// Every argument is whatever the caller sent.
const stylist = z.guid();
const date = z.iso.date();
const minute = z.number().int().min(0).max(1440);
const hours = z.array(z.object({weekday: z.number().int().min(1).max(7), start: minute, end: minute}).refine((r) => r.start < r.end)).max(28).nullable();
const leave = z.object({from: date, to: date}).refine(({from, to}) => from <= to && to <= addDays(from, MAX_LEAVE_DAYS - 1));
const proposal = z.union([z.object({hours}), z.object({leave})]);
const invalid: Failure = {ok: false, message: 'Invalid request.'};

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

export async function saveHours(id: unknown, version: unknown, week: unknown): Promise<SaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: stylist, version: z.union([z.string().max(200), z.number()]), week: hours}).safeParse({id, version, week});
  if (!input.success) return invalid;
  const sent = await send(token, hoursResponse, 'PUT', `/${input.data.id}/hours`, {version: input.data.version, hours: toWire(input.data.week)});
  return sent.ok ? {ok: true, ...sent.data} : sent;
}

export async function addLeave(id: unknown, from: unknown, to: unknown, reason: unknown): Promise<LeaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: stylist, days: leave, reason: z.string().trim().max(80)}).safeParse({id, days: {from, to}, reason});
  if (!input.success) return invalid;
  const sent = await send(token, addedResponse, 'POST', `/${input.data.id}/leave`, {...input.data.days, reason: input.data.reason});
  return sent.ok ? {ok: true, count: sent.data.added} : sent;
}

export async function removeLeave(id: unknown, from: unknown, to: unknown): Promise<LeaveResult> {
  const token = await owner(true);
  if (!token) return SIGNED_OUT;
  const input = z.object({id: stylist, days: leave}).safeParse({id, days: {from, to}});
  if (!input.success) return invalid;
  const sent = await send(token, removedResponse, 'DELETE', `/${input.data.id}/leave`, undefined, input.data.days);
  return sent.ok ? {ok: true, count: sent.data.removed} : sent;
}

export async function checkChange(id: unknown, change: unknown): Promise<CheckResult> {
  const token = await owner();
  if (!token) return SIGNED_OUT;
  const input = z.object({id: stylist, change: proposal}).safeParse({id, change});
  if (!input.success) return invalid;
  const body = 'hours' in input.data.change ? {hours: toWire(input.data.change.hours)} : input.data.change;
  const sent = await send(token, checkResponse, 'POST', `/${input.data.id}/check`, body);
  return sent.ok ? {ok: true, conflicts: sent.data.conflicts.map(toAppointment)} : sent;
}

export async function previewSlots(id: unknown, day: unknown, serviceId: unknown, week?: unknown): Promise<PreviewResult> {
  const token = await owner();
  if (!token) return SIGNED_OUT;
  const input = z.object({id: stylist, day: date, service: z.guid(), week: hours.optional()}).safeParse({id, day, service: serviceId, week});
  if (!input.success) return invalid;
  const {data} = input;
  const sent = await send(token, previewResponse, 'POST', `/${data.id}/preview`, {
    date: data.day, service_id: data.service, ...(data.week === undefined ? {} : {hours: toWire(data.week)}),
  });
  return sent.ok
    ? {ok: true, slots: sent.data.slots.map((s) => ({start: s.start_minute, reason: s.reason})), closedReason: sent.data.closed_reason}
    : sent;
}
