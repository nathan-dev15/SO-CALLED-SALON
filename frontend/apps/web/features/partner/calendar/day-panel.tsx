'use client';
import {formatDate, formatTime, plural, weekday} from './dates';
import {rupees, shortRef} from './model';
import theme from './theme.module.css';
import type {CalendarState} from './useCalendar';
import styles from './day-panel.module.css';

export function DayPanel({calendar}: {calendar: CalendarState}) {
  const {date, today, view, openRef, stylists, board, ready, failure, nextBusyDay, laterDay, bookingsOn, awayOn, closureOn, setOpenRef, setView, select, tone} = calendar;
  const mine = bookingsOn(date);
  const next = ready && mine.length === 0 ? nextBusyDay : null;
  const target = next ?? date;
  const away = awayOn(date);
  const names = away.map((s) => s.name).join(', ');
  const closure = closureOn(date);
  const closedWeekday = board.hours.length > 0 && !board.hours.some((range) => range.weekday === weekday(date) + 1);
  const closed = closure ? `The salon is closed for ${closure.name}.` : closedWeekday ? 'The salon is closed.' : null;
  const status = !ready ? (failure ? 'Bookings not loaded.' : 'Loading bookings…') : mine.length ? plural(mine.length, 'booking') : closed ?? 'No appointments for this date.';

  return (
    <section aria-label="Bookings for the selected day" className={styles.panel}>
      <div>
        <h2 className={styles.title}>{date === today ? 'Today' : formatDate(date, {weekday: 'long'})}, {formatDate(date, {day: 'numeric', month: 'short'})}</h2>
        <p className={`mt-1 ${theme.muted}`}>{status}</p>
      </div>
      {closure && mine.length > 0 && <p className={styles.leave}>{closed}</p>}
      {away.length > 0 && <p className={styles.leave}>{names} {away.length === 1 ? 'is' : 'are'} on personal leave</p>}
      {next && <h3 className={styles.next}>Next bookings: {formatDate(next, {weekday: 'short', day: 'numeric', month: 'short'})}</h3>}
      {ready && mine.length === 0 && !next && laterDay && (
        <button type="button" className={styles.openDay} onClick={() => select(laterDay)}>
          Next booking: {formatDate(laterDay, {weekday: 'short', day: 'numeric', month: 'short'})}
        </button>
      )}
      <ul className="grid gap-2">
        {bookingsOn(target).map((booking) => {
          const stylist = stylists.get(booking.stylistId);
          const branch = board.branches.find((b) => b.id === booking.branchId);
          const open = openRef === booking.id;
          const rows: [string, string | undefined][] = [
            ['Stylist', stylist?.name],
            ['Service time', `${formatTime(booking.start)} – ${formatTime(booking.end)}`],
            ['Status', booking.status],
            ['Branch', branch?.name ?? '—'],
            ['Service value', rupees(booking.total)],
            ['Reference', shortRef(booking.id)],
          ];
          return (
            <li key={booking.id} className={styles.card}>
              <button type="button" className={styles.summary} aria-expanded={open} onClick={() => setOpenRef(open ? null : booking.id)}>
                <span aria-hidden="true" className={`${styles.avatar} ${tone(booking.stylistId)}`}>{stylist?.name[0]}</span>
                <span className="min-w-0 flex-1">
                  <strong className="block truncate">{booking.customer}</strong>
                  <span className={`block truncate text-[13px] ${theme.muted}`}>{booking.service}</span>
                </span>
                <span className="flex-none text-right">
                  <strong className="block">{formatTime(booking.start)}</strong>
                  <span className={`block text-[13px] ${theme.muted}`}>{booking.end - booking.start} min</span>
                </span>
              </button>
              {open && (
                <dl className={styles.details}>
                  {rows.map(([name, value]) => (
                    <div key={name}><dt>{name}</dt><dd>{value}</dd></div>
                  ))}
                </dl>
              )}
            </li>
          );
        })}
      </ul>
      {(view !== 'Day' || next) && (
        <button type="button" className={styles.openDay} onClick={() => { select(target, openRef); setView('Day'); }}>
          Open {formatDate(target, {weekday: 'short', day: 'numeric', month: 'short'})} in day view
        </button>
      )}
    </section>
  );
}
