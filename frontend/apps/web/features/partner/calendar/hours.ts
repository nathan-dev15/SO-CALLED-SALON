import type {OpeningHours} from './model';

const DEFAULT_OPEN = 9 * 60;
const DEFAULT_CLOSE = 20 * 60;

type Span = {start: number; end: number};
export type Shade = Span & {label: 'Closed' | 'Break'};

/** The grid covers the opening hours of the week and every booking shown, in whole hours. */
export function gridSpan(hours: OpeningHours[], bookings: Span[]): Span {
  const opening = hours.length ? hours : [{start: DEFAULT_OPEN, end: DEFAULT_CLOSE}];
  const all = [...opening, ...bookings];
  return {
    start: Math.floor(Math.min(...all.map((span) => span.start)) / 60) * 60,
    end: Math.ceil(Math.max(...all.map((span) => span.end)) / 60) * 60,
  };
}

/** The parts of one ISO weekday when the salon is not open. Between two opening ranges it is a break. */
export function shades(hours: OpeningHours[], isoWeekday: number, grid: Span): Shade[] {
  // With no hours saved at all there is nothing to say about when the salon is closed.
  if (!hours.length) return [];
  const ranges = hours.filter((range) => range.weekday === isoWeekday).sort((a, b) => a.start - b.start);
  const out: Shade[] = [];
  let at = grid.start;
  for (const range of ranges) {
    if (range.start > at) out.push({start: at, end: range.start, label: at === grid.start ? 'Closed' : 'Break'});
    at = Math.max(at, range.end);
  }
  if (at < grid.end) out.push({start: at, end: grid.end, label: 'Closed'});
  return out;
}
