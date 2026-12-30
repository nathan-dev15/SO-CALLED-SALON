/** Calendar date as YYYY-MM-DD, in the salon's local time. */
export type DateKey = string;

const SALON_ZONE = 'Asia/Kolkata';

// Noon UTC keeps date keys free of daylight-saving and time-zone shifts.
const parse = (key: DateKey) => new Date(`${key}T12:00:00Z`);
const toKey = (date: Date): DateKey => date.toISOString().slice(0, 10);

/** The salon's date and time of day for an instant, whatever the zone of the machine. */
export function toSalonTime(instant: string | number | Date): {date: DateKey; minutes: number} {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {timeZone: SALON_ZONE, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'})
      .formatToParts(new Date(instant))
      .map((part) => [part.type, part.value]),
  );
  return {date: `${parts.year}-${parts.month}-${parts.day}`, minutes: Number(parts.hour) * 60 + Number(parts.minute)};
}

export function addDays(key: DateKey, count: number): DateKey {
  const date = parse(key);
  date.setUTCDate(date.getUTCDate() + count);
  return toKey(date);
}

export const monthStart = (key: DateKey): DateKey => `${key.slice(0, 7)}-01`;

/** First day of the month `count` months away. */
export function addMonths(key: DateKey, count: number): DateKey {
  const date = parse(monthStart(key));
  date.setUTCMonth(date.getUTCMonth() + count);
  return toKey(date);
}

/** 0 = Monday, 6 = Sunday. */
export const weekday = (key: DateKey) => (parse(key).getUTCDay() + 6) % 7;
export const weekStart = (key: DateKey) => addDays(key, -weekday(key));
export const sameMonth = (a: DateKey, b: DateKey) => a.slice(0, 7) === b.slice(0, 7);
export const dayNumber = (key: DateKey) => Number(key.slice(8));

export function daysBetween(first: DateKey, last: DateKey): DateKey[] {
  const days: DateKey[] = [];
  for (let day = first; day <= last; day = addDays(day, 1)) days.push(day);
  return days;
}

/** The whole weeks around the month of a date: what must be loaded to show it in any view. */
export const monthWeeks = (key: DateKey): {from: DateKey; to: DateKey} => ({
  from: weekStart(monthStart(key)),
  to: addDays(weekStart(addDays(addMonths(key, 1), -1)), 6),
});

/** What is asked for from a first day: eight weeks, so the next busy day is usually known. The limit is 62 days. */
export const loadedUntil = (from: DateKey) => addDays(from, 55);

export const formatDate = (key: DateKey, options: Intl.DateTimeFormatOptions) =>
  parse(key).toLocaleDateString('en-GB', {...options, timeZone: 'UTC'});

export function formatTime(minutes: number, withPeriod = true) {
  const hour = Math.floor(minutes / 60) % 24;
  const time = `${hour % 12 || 12}:${String(minutes % 60).padStart(2, '0')}`;
  return withPeriod ? `${time} ${hour < 12 ? 'AM' : 'PM'}` : time;
}

export const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;
