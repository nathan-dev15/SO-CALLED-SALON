'use client';
import Link from 'next/link';
import {ListHeading} from '@salon/ui/heading';
import {BranchPicker} from './branch-picker';
import {CalendarToolbar} from './calendar-toolbar';
import {plural, type DateKey} from './dates';
import {DayPanel} from './day-panel';
import type {BoardResult} from './model';
import {MonthGrid} from './month-grid';
import {TimeGrid} from './time-grid';
import theme from './theme.module.css';
import {useCalendar} from './useCalendar';
import styles from './salon-calendar.module.css';

export function SalonCalendar({initial, today}: {initial: BoardResult; today: DateKey}) {
  const calendar = useCalendar(initial, today);
  const {board, hasBoard, view, range, stylistId, ready, failure} = calendar;
  const total = range.reduce((sum, day) => sum + calendar.bookingsOn(day).length, 0);
  const busy = range.filter((day) => calendar.bookingsOn(day).length > 0).length;
  const leave = range.filter(calendar.isLeave).length;
  const loading = !ready && !failure;

  return (
    <div className={`flex flex-col gap-4 ${theme.theme}`}>
      <ListHeading
        title="Calendar"
        lead={hasBoard ? `${board.salonName} · All salon appointments` : 'All salon appointments'}
        action={
          <div className={styles.actions}>
            {board.branches.length > 0 && <BranchPicker calendar={calendar} />}
            <Link href="/partner/appointments" className={styles.primary}>Manage appointments</Link>
          </div>
        }
      />

      {failure && (
        <div role="alert" className={styles.failure}>
          <p>
            {failure.message}
            {/* A new tab, so that the view and filters chosen here stay. */}
            {failure.signIn && <> <a href="/partner/login" target="_blank" rel="noopener">Sign in again (opens in a new tab)</a>, then try again.</>}
          </p>
          <button type="button" className={styles.retry} onClick={calendar.retry}>Try again</button>
        </div>
      )}
      {hasBoard && board.branches.length === 0 && ready && (
        <p className={styles.notice}>No active branches yet. <Link href="/partner/branches">Add a branch</Link></p>
      )}
      {hasBoard && board.stylists.length === 0 && ready && (
        <p className={styles.notice}>No stylists yet. <Link href="/partner/stylists">Add a stylist</Link></p>
      )}
      {!hasBoard && loading && <p role="status" className={styles.notice}>Loading bookings…</p>}

      {hasBoard && (
        <>
          <CalendarToolbar calendar={calendar} />

          <div className={styles.layout}>
            <section aria-label={`${view} calendar`} aria-busy={loading} className={styles.board}>
              {view === 'Month' ? <MonthGrid calendar={calendar} /> : <TimeGrid calendar={calendar} />}
              <div className={styles.summary}>
                {ready ? (
                  <p>
                    <strong>{total}</strong> {total === 1 ? 'booking' : 'bookings'}
                    {view !== 'Day' && <> · <strong>{busy}</strong> {busy === 1 ? 'day' : 'days'} with bookings</>}
                    {view === 'Month' && <> · <strong>{leave}</strong> {stylistId ? (leave === 1 ? 'leave day' : 'leave days') : 'days all stylists on leave'}</>}
                  </p>
                ) : (
                  <p aria-hidden="true">{loading ? 'Loading bookings…' : 'Bookings not loaded'}</p>
                )}
                <p>Salon local time (IST)</p>
              </div>
              <p className="sr-only" role="status">{ready ? `${plural(total, 'booking')} shown` : loading ? 'Loading bookings…' : ''}</p>
            </section>
            <DayPanel calendar={calendar} />
          </div>
        </>
      )}
    </div>
  );
}
