/**
 * Pure rules, with no React. The server stores only open ranges: a break is the gap between two of them.
 * The form shows the reference's four parts of a day, so this file turns one into the other.
 */
import {addDays, addMonths, daysBetween, formatDate, formatTime, monthStart, weekStart, type DateKey} from '../calendar/dates';

/** An open range, in minutes after midnight. `weekday` is ISO: 1 Monday to 7 Sunday. */
export type Range = {weekday: number; start: number; end: number};
export type Span = {start: number; end: number};
export type Session = {on: boolean; start: string; end: string};
export type SessionKey = 'morning' | 'evening' | 'lunch' | 'rest';
export type DayRule = Record<SessionKey, Session> & {enabled: boolean};

export const SESSIONS: {key: SessionKey; name: string}[] = [
  {key: 'morning', name: 'Morning session'},
  {key: 'evening', name: 'Evening session'},
  {key: 'lunch', name: 'Lunch break'},
  {key: 'rest', name: 'Additional break'},
];
export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const MAX_RANGES = 28;
export const MAX_LEAVE_DAYS = 62;
export const MAX_LEAVE_AHEAD = 366;
/** The most open periods one date may have. */
export const MAX_PERIODS = 4;
export const MAX_REASON = 80;
export const INTERVALS = [5, 10, 15, 20, 30, 60];
export const NOTICES = [0, 5, 10, 15, 30, 60, 120];
/** Where a change of hours applies: `weekly` is the regular schedule, the others are dates with their own hours. */
export type Scope = 'date' | 'week' | 'month' | 'weekly';

export const defaultDay = (): DayRule => ({
  enabled: true,
  morning: {on: true, start: '09:00', end: '13:00'},
  evening: {on: true, start: '14:00', end: '20:00'},
  lunch: {on: true, start: '13:00', end: '14:00'},
  rest: {on: false, start: '16:00', end: '16:15'},
});

/** Minutes after midnight, or NaN while a time field is empty. */
export function toMinutes(time: string) {
  const [hours, minutes] = time.split(':');
  return hours && minutes ? Number(hours) * 60 + Number(minutes) : Number.NaN;
}
const toTime = (minutes: number) => {
  const shown = Math.min(minutes, 1439);
  return `${String(Math.floor(shown / 60)).padStart(2, '0')}:${String(shown % 60).padStart(2, '0')}`;
};
const session = (start: number, end: number): Session => ({on: true, start: toTime(start), end: toTime(end)});
const sorted = (spans: Span[]) => [...spans].sort((a, b) => a.start - b.start);

/** Sorted spans with those that touch or overlap joined. */
function joined(spans: Span[]): Span[] {
  const result: Span[] = [];
  for (const span of sorted(spans)) {
    const last = result.at(-1);
    if (last && span.start <= last.end) last.end = Math.max(last.end, span.end);
    else result.push({start: span.start, end: span.end});
  }
  return result;
}

/** One weekday of the stored week as the form shows it. `extra`: it has more breaks than the form holds. */
export function dayRule(week: Range[], weekday: number): {rule: DayRule; extra: boolean} {
  const open = joined(week.filter((r) => r.weekday === weekday));
  const off = defaultDay();
  off.lunch.on = false;
  const first = open[0];
  const last = open.at(-1);
  if (!first || !last) return {rule: {...defaultDay(), enabled: false}, extra: false};
  if (open.length === 1) {
    const whole = session(first.start, first.end);
    const evening = first.start >= 12 * 60;
    return {
      rule: {...off, morning: evening ? {...off.morning, on: false} : whole, evening: evening ? whole : {...off.evening, on: false}},
      extra: false,
    };
  }
  const gaps = open.slice(1).map((next, i) => ({start: open[i]!.end, end: next.start, after: i}));
  // Lunch is the gap that starts nearest 1 PM.
  const [lunch, rest] = [...gaps].sort((a, b) => Math.abs(a.start - 780) - Math.abs(b.start - 780));
  return {
    rule: {
      ...off,
      morning: session(first.start, open[lunch!.after]!.end),
      evening: session(open[lunch!.after + 1]!.start, last.end),
      lunch: session(lunch!.start, lunch!.end),
      rest: rest ? session(rest.start, rest.end) : off.rest,
    },
    extra: gaps.length > 2,
  };
}

const sessionSpans = (rule: DayRule, keys: SessionKey[]) =>
  keys.filter((key) => rule[key].on).map((key) => ({start: toMinutes(rule[key].start), end: toMinutes(rule[key].end)}));

export const openSessions = (rule: DayRule) => (rule.enabled ? sorted(sessionSpans(rule, ['morning', 'evening'])) : []);

/** The open ranges of a day: its sessions with the breaks cut out. */
export function rangesFromRule(rule: DayRule): Span[] {
  let open = joined(openSessions(rule).filter((s) => s.start < s.end));
  for (const stop of sessionSpans(rule, ['lunch', 'rest'])) {
    open = open.flatMap((span) =>
      stop.start < span.end && span.start < stop.end
        ? [{start: span.start, end: stop.start}, {start: stop.end, end: span.end}].filter((part) => part.start < part.end)
        : [span],
    );
  }
  return open;
}

const order = (a: Range, b: Range) => a.weekday - b.weekday || a.start - b.start;

/** The week with the chosen weekdays replaced by the rule. Other days are kept exactly as stored. */
export const applyRule = (week: Range[], rule: DayRule, days: number[]): Range[] =>
  [...week.filter((r) => !days.includes(r.weekday)), ...days.flatMap((weekday) => rangesFromRule(rule).map((span) => ({weekday, ...span})))].sort(order);

export const sameHours = (a: Range[], b: Range[]) => {
  const key = (week: Range[]) => [...week].sort(order).map((r) => `${r.weekday}:${r.start}-${r.end}`).join();
  return key(a) === key(b);
};

export const openMinutes = (spans: Span[]) => spans.reduce((total, span) => total + span.end - span.start, 0);

export function checkDay(rule: DayRule): string | null {
  const wrong = SESSIONS.find(({key}) => rule[key].on && !(toMinutes(rule[key].start) < toMinutes(rule[key].end)));
  if (wrong) return `${wrong.name}: the end time must be after the start time.`;
  if (!rule.enabled) return null;
  if (!rule.morning.on && !rule.evening.on) return 'Turn on a session, or switch off “Open for bookings”.';
  const [first, second] = openSessions(rule);
  if (first && second && second.start < first.end) return 'Morning and evening sessions must not overlap.';
  const periods = rangesFromRule(rule).length;
  if (periods > MAX_PERIODS) return `A day can have at most ${MAX_PERIODS} open periods. Switch off a break.`;
  return periods ? null : 'The breaks leave no open time.';
}

export function checkWeek(week: Range[]): string | null {
  if (week.length === 0) return 'A week with every day closed cannot be saved. Leave at least one day open, or add leave instead.';
  return week.length > MAX_RANGES ? 'This week has too many breaks to save. Switch some of them off.' : null;
}

export function checkLeave(from: DateKey, to: DateKey, today: DateKey, what: 'Leave' | 'A block' = 'Leave'): string | null {
  if (!from || !to || to < from) return 'The last day must be on or after the first day.';
  if (from < today) return `${what} cannot start in the past.`;
  if (to > addDays(today, MAX_LEAVE_AHEAD)) return `${what} can be added up to ${MAX_LEAVE_AHEAD} days ahead.`;
  return to > addDays(from, MAX_LEAVE_DAYS - 1) ? `Add at most ${MAX_LEAVE_DAYS} days at a time.` : null;
}

export type LeaveBlock = {from: DateKey; to: DateKey; reason: string};
/** Consecutive days with one reason, shown and removed as one. */
export function groupLeave(leave: {date: DateKey; reason: string}[]): LeaveBlock[] {
  const blocks: LeaveBlock[] = [];
  for (const day of [...leave].sort((a, b) => a.date.localeCompare(b.date))) {
    const last = blocks.at(-1);
    if (last && last.reason === day.reason && addDays(last.to, 1) === day.date && day.date < addDays(last.from, MAX_LEAVE_DAYS)) last.to = day.date;
    else blocks.push({from: day.date, to: day.date, reason: day.reason});
  }
  return blocks;
}

export const shortDate = (date: DateKey) =>
  `${formatDate(date, {weekday: 'short'})} ${formatDate(date, {day: 'numeric', month: 'short'})}`;
export const briefTime = (minutes: number) => formatTime(minutes).replace(':00', '');
/** 1 Monday to 7 Sunday. */
export const isoWeekday = (date: DateKey) => new Date(`${date}T12:00:00Z`).getUTCDay() || 7;

export function checkReason(reason: string): string | null {
  if (reason.includes('\0')) return 'The reason has a character that cannot be saved.';
  return reason.trim().length > MAX_REASON ? `The reason can be at most ${MAX_REASON} characters.` : null;
}

/** What the "Leave and blocks" form holds. Times are `HH:MM`. */
export type BlockDraft = {allDay: boolean; from: DateKey; to: DateKey; start: string; end: string; reason: string};

/** `now` is the salon's time of day, in minutes after midnight. */
export function checkBlock(block: Omit<BlockDraft, 'allDay'>, today: DateKey, now: number): string | null {
  const days = checkLeave(block.from, block.to, today, 'A block');
  if (days) return days;
  const start = toMinutes(block.start);
  const end = toMinutes(block.end);
  if (!(start < end)) return 'The end time must be after the start time.';
  if (block.from === today && end <= now) return 'A block for today must end after the present time.';
  return checkReason(block.reason);
}

/** The dates a date, week or month scope changes: the chosen weekdays, from today to a year ahead. */
export function scopeDates(scope: Scope, date: DateKey, days: number[], today: DateKey): DateKey[] {
  if (scope === 'weekly') return [];
  const all = scope === 'date' ? [date]
    : scope === 'week' ? daysBetween(weekStart(date), addDays(weekStart(date), 6))
    : daysBetween(monthStart(date), addDays(addMonths(date, 1), -1));
  const latest = addDays(today, MAX_LEAVE_AHEAD);
  return all.filter((day) => day >= today && day <= latest && (scope === 'date' || days.includes(isoWeekday(day))));
}

/** Ordered dates as unbroken ranges. */
export function contiguous(dates: DateKey[]): {from: DateKey; to: DateKey}[] {
  const ranges: {from: DateKey; to: DateKey}[] = [];
  for (const date of dates) {
    const last = ranges.at(-1);
    if (last && addDays(last.to, 1) === date) last.to = date;
    else ranges.push({from: date, to: date});
  }
  return ranges;
}

export type TimeBlock = Span & {groupId: string; date: DateKey; reason: string};
export type BlockGroup = Span & {groupId: string; from: DateKey; to: DateKey; days: number; reason: string};
/** The days of one saved block, shown and removed as one. */
export function groupBlocks(blocks: TimeBlock[]): BlockGroup[] {
  const groups = new Map<string, BlockGroup>();
  for (const {date, ...block} of [...blocks].sort((a, b) => a.date.localeCompare(b.date) || a.start - b.start)) {
    const group = groups.get(block.groupId);
    if (group) Object.assign(group, {to: date, days: group.days + 1});
    else groups.set(block.groupId, {...block, from: date, to: date, days: 1});
  }
  return [...groups.values()];
}
