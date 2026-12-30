'use client';
import {cssProps} from './css';
import {formatDate, formatTime, plural, weekday, type DateKey} from './dates';
import {gridSpan, shades} from './hours';
import type {Booking, Stylist} from './model';
import theme from './theme.module.css';
import type {CalendarState} from './useCalendar';
import styles from './time-grid.module.css';

const HOUR_HEIGHT = 76;
const toPx = (minutes: number) => (minutes * HOUR_HEIGHT) / 60;

type Column = {key: string; title: string; note: string; bookings: Booking[]; day: DateKey; off: boolean; stylist?: Stylist; tone?: 'selected' | 'today'; onPick: () => void};
type Placed = {booking: Booking; lane: number; lanes: number};

/** Puts overlapping bookings side by side. */
function layOut(bookings: Booking[]): Placed[] {
  const laneEnds: number[] = [];
  const placed = bookings.map((booking) => {
    const free = laneEnds.findIndex((end) => end <= booking.start);
    const lane = free < 0 ? laneEnds.length : free;
    laneEnds[lane] = booking.end;
    return {booking, lane};
  });
  return placed.map(({booking, lane}) => {
    const clash = bookings.some((other) => other !== booking && other.start < booking.end && booking.start < other.end);
    return clash ? {booking, lane, lanes: laneEnds.length} : {booking, lane: 0, lanes: 1};
  });
}

export function TimeGrid({calendar}: {calendar: CalendarState}) {
  const {board, ready, view, date, today, range, team, shown, stylistId, stylists, openRef, bookingsOn, awayOn, closureOn, select, pickStylist, tone} = calendar;

  const columns: Column[] =
    view === 'Day'
      ? shown.map((stylist) => {
          const bookings = bookingsOn(date).filter((b) => b.stylistId === stylist.id);
          const count = ready ? plural(bookings.length, 'booking') : '…';
          return {
            key: stylist.id, title: stylist.name, stylist, bookings, day: date,
            note: (team.length > 3 && !stylistId) || !stylist.specialty ? count : `${stylist.specialty} · ${count}`,
            off: awayOn(date).some((s) => s.id === stylist.id),
            onPick: () => pickStylist(stylistId === stylist.id ? null : stylist.id),
          };
        })
      : range.map((day) => {
          const bookings = bookingsOn(day);
          const away = awayOn(day)[0];
          return {
            key: day, title: formatDate(day, {weekday: 'short', day: 'numeric'}), bookings, day,
            note: !ready ? '…' : away && !stylistId ? `${away.name} off` : plural(bookings.length, 'booking'),
            off: Boolean(stylistId && away),
            tone: day === date ? 'selected' : day === today ? 'today' : undefined,
            onPick: () => select(day),
          };
        });

  if (!columns.length) return <p className={styles.empty}>No stylists to show.</p>;

  const grid = gridSpan(board.hours, columns.flatMap((column) => column.bookings));
  const height = toPx(grid.end - grid.start);
  const hours = Array.from({length: (grid.end - grid.start) / 60 + 1}, (_, i) => grid.start + i * 60);
  const band = (start: number, end: number) => cssProps({top: `${toPx(start - grid.start)}px`, height: `${toPx(end - start)}px`});

  const closedFor = (column: Column) => {
    const closure = closureOn(column.day);
    if (closure) return `Closed · ${closure.name}`;
    const wholeDay = board.hours.length > 0 && !board.hours.some((h) => h.weekday === weekday(column.day) + 1);
    return wholeDay ? 'Closed' : column.off ? 'Personal leave' : null;
  };

  return (
    <div tabIndex={0} role="group" aria-label="Time grid, scrollable" className={styles.scroller}>
      <div ref={cssProps({
        '--tracks': `50px repeat(${columns.length}, minmax(0, 1fr))`,
        '--grid-height': `${height}px`,
        '--hour': `${HOUR_HEIGHT}px`,
        'min-width': `${view === 'Day' ? Math.max(300, columns.length * 134 + 50) : 760}px`,
      })}>
        <div className={styles.header}>
          <span className={`self-end pb-2.5 pl-0.5 text-[11px] ${theme.muted}`}>IST</span>
          {columns.map((column) => (
            <div key={column.key} className="min-w-0 px-[3px] pt-0.5 pb-2">
              <button type="button" className={styles.heading} data-tone={column.tone} onClick={column.onPick}>
                {column.stylist && <span aria-hidden="true" className={`${styles.avatar} ${tone(column.stylist.id)}`}>{column.stylist.name[0]}</span>}
                <span className="min-w-0 leading-[1.35]">
                  <strong className="block truncate">{column.title}</strong>
                  <span className="block truncate text-xs text-[#4a574d]">{column.note}</span>
                </span>
              </button>
            </div>
          ))}
        </div>
        <div className={styles.body}>
          <div className={styles.hours}>
            {hours.map((minutes) => <span key={minutes} ref={cssProps({top: `${toPx(minutes - grid.start)}px`})}>{formatTime(minutes).replace(':00', '')}</span>)}
          </div>
          {columns.map((column) => {
            const closed = closedFor(column);
            return (
              <div key={column.key} className={styles.column}>
                {closed ? (
                  <div className={styles.block} ref={band(grid.start, grid.end)}>{closed}</div>
                ) : (
                  shades(board.hours, weekday(column.day) + 1, grid).map((shade) => (
                    <div key={shade.start} className={styles.block} ref={band(shade.start, shade.end)}>{shade.label}</div>
                  ))
                )}
                {layOut(column.bookings).map(({booking, lane, lanes}) => {
                  const stylist = stylists.get(booking.stylistId);
                  const time = formatTime(booking.start, false);
                  const narrow = lanes > 1;
                  return (
                    <button
                      key={booking.id}
                      type="button"
                      className={`${styles.event} ${tone(booking.stylistId)}`}
                      data-open={openRef === booking.id}
                      aria-label={`${booking.customer}, ${booking.service}, ${formatTime(booking.start)} to ${formatTime(booking.end)}, ${stylist?.name ?? ''}, ${booking.status}`}
                      ref={cssProps({
                        top: `${toPx(booking.start - grid.start)}px`,
                        height: `${Math.max(18, toPx(booking.end - booking.start) - 1)}px`,
                        left: `calc(${(lane / lanes) * 100}% + 2px)`,
                        width: `calc(${100 / lanes}% - 4px)`,
                        'padding-inline': narrow ? '4px' : '7px',
                      })}
                      onClick={() => select(booking.date, booking.id)}
                    >
                      <span className="block truncate"><strong>{booking.customer}</strong>{!narrow && ` ${time}`}</span>
                      {booking.end - booking.start >= 25 && <span className="block truncate">{narrow ? time : booking.service}</span>}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
