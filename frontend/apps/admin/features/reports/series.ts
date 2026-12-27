import {istDate, type RecordRow} from '@salon/ui';
import type {Point} from '@salon/ui';

export const SPANS = {day: 'Day', week: 'Week', month: 'Month'} as const;
export const METRICS = {bookings: 'Bookings', revenue: 'Booking revenue', new_salons: 'New salons'} as const;
export type Span = keyof typeof SPANS;
export type Metric = keyof typeof METRICS;

export const amount = (row: RecordRow, key: string) => Number(row.values[key]) || 0;

const DAY = 86_400_000;
const utc = (day: string) => new Date(`${day}T00:00:00Z`);
const iso = (date: Date) => date.toISOString().slice(0, 10);

/** `day` as `YYYY-MM-DD` in India. */
export const indiaToday = (now = new Date()) => iso(new Date(now.getTime() + 330 * 60_000));
export const daysBefore = (day: string, days: number) => iso(new Date(utc(day).getTime() - days * DAY));
/** The first day of the month `months` before the month of `day`. */
export function monthStart(day: string, months: number): string {
  const date = utc(day);
  return iso(new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - months, 1)));
}

const monday = (day: string) => daysBefore(day, (utc(day).getUTCDay() + 6) % 7);
const short = (day: string) => istDate(day).replace(/ \d{4}$/, '');
const BUCKETS: Record<Span, {count: number; key: (day: string) => string; start: (today: string, back: number) => string; label: (start: string) => string; tick: (start: string) => string}> = {
  day: {count: 14, key: (d) => d, start: (today, back) => daysBefore(today, back), label: istDate, tick: short},
  week: {count: 8, key: monday, start: (today, back) => daysBefore(monday(today), back * 7), label: (s) => `Week of ${istDate(s)}`, tick: short},
  month: {count: 6, key: (d) => `${d.slice(0, 7)}-01`, start: (today, back) => monthStart(today, back), label: (s) => istDate(s).replace(/^\d+ /, ''), tick: (s) => istDate(s).replace(/^\d+ | \d{4}$/g, '')},
};

/** The daily rows added up per day, week or month, oldest first. Days with no row count as zero. */
export function series(rows: RecordRow[], span: Span, metric: Metric, today: string): Point[] {
  const bucket = BUCKETS[span];
  const totals = new Map<string, number>();
  for (const row of rows) {
    const key = bucket.key(String(row.values.period));
    totals.set(key, (totals.get(key) ?? 0) + amount(row, metric));
  }
  return Array.from({length: bucket.count}, (_, i) => {
    const start = bucket.start(today, bucket.count - 1 - i);
    // Every second day, so the short dates do not run together.
    const tick = span === 'day' && i % 2 === 0 ? '' : bucket.tick(start);
    return {label: bucket.label(start), value: totals.get(start) ?? 0, tick};
  });
}
