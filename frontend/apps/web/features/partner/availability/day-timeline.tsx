import {cssProps} from '../calendar/css';
import {formatTime} from '../calendar/dates';
import theme from '../calendar/theme.module.css';
import {briefTime, checkDay, openMinutes, openSessions, rangesFromRule, toMinutes} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './day-timeline.module.css';

const TICK = 120;

/** One picture of the day: sessions, breaks, blocks, leave or holiday, and bookings. */
export function DayTimeline({state}: {state: AvailabilityState}) {
  const {data, rule, stylist, date, dayBookings, ready} = state;
  const leave = stylist.leave.find((l) => l.date === date);
  const closure = data.closures.find((c) => c.date === date);
  // A salon holiday comes before the stylist's own leave.
  const away = closure ? closure.name : leave ? leave.reason || 'On leave' : undefined;
  const blocks = stylist.blocks.filter((b) => b.date === date);
  const sessions = openSessions(rule).filter((s) => s.start < s.end);
  const stops = (rule.enabled ? [{...rule.lunch, name: 'Lunch'}, {...rule.rest, name: 'Break'}] : [])
    .filter((s) => s.on)
    .map((s) => ({start: toMinutes(s.start), end: toMinutes(s.end), name: s.name}))
    .filter((s) => s.start < s.end);
  const blocked = blocks.map((b) => ({start: b.start, end: b.end, name: b.reason || 'Blocked'}));
  if (away) stops.push({start: 0, end: 1440, name: away});
  const from = Math.floor(Math.min(8 * 60, ...sessions.map((s) => s.start)) / 60) * 60;
  const to = Math.ceil(Math.max(21 * 60, ...sessions.map((s) => s.end)) / 60) * 60;
  const place = (start: number, end: number) => {
    const left = Math.max(from, start);
    return cssProps({left: `${((left - from) / (to - from)) * 100}%`, width: `${((Math.min(to, end) - left) / (to - from)) * 100}%`});
  };
  const ticks = Array.from({length: Math.floor((to - from) / TICK) + 1}, (_, i) => from + i * TICK);
  const open = blocks.reduce(
    (spans, b) => spans.flatMap((s) => (b.start < s.end && s.start < b.end ? [{start: s.start, end: b.start}, {start: b.end, end: s.end}].filter((p) => p.start < p.end) : [s])),
    rangesFromRule(rule),
  );
  const total = away || !rule.enabled ? 0 : openMinutes(open);
  const summary = away ?? (sessions.length ? sessions.map((s) => `${formatTime(s.start)} to ${formatTime(s.end)}`).join(', ') : 'closed');

  return (
    <div className="pb-2.5">
      <div aria-hidden="true" className={styles.ticks}>
        {ticks.map((minute) => <span key={minute} ref={cssProps({left: `${((minute - from) / (to - from)) * 100}%`})}>{briefTime(minute)}</span>)}
      </div>
      <div role="img" aria-label={`Day overview: ${summary}.${ready ? ` ${dayBookings.length} booked.` : ''}`} className={styles.line}>
        {sessions.map((s) => <span key={s.start} className={styles.session} ref={place(s.start, s.end)}><span>{briefTime(s.start)} – {briefTime(s.end)}</span></span>)}
        {stops.map((s) => <span key={`${s.name}-${s.start}`} className={away && s.name === away ? styles.blocked : styles.break} ref={place(s.start, s.end)}><span>{s.name}</span></span>)}
        {blocked.map((s) => <span key={`block-${s.start}`} className={styles.blocked} ref={place(s.start, s.end)}><span>{s.name}</span></span>)}
        {dayBookings.map((b) => <span key={b.id} className={styles.booking} ref={place(b.start, b.end)} />)}
      </div>
      <p className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[13px]">
        <strong>{checkDay(rule) ? 'Check the times' : `${Math.floor(total / 60)} h${total % 60 ? ` ${total % 60} min` : ''} open`}</strong>
        {away && <span>{closure ? `Salon holiday: ${away}` : `On leave: ${leave?.reason || 'full day'}`}</span>}
        {dayBookings.map((b) => <span key={b.id} className={styles.tag}>{formatTime(b.start)} {b.customer}</span>)}
        {dayBookings.length === 0 && <span className={theme.muted}>{ready ? 'No appointments yet' : 'Loading appointments…'}</span>}
      </p>
    </div>
  );
}
