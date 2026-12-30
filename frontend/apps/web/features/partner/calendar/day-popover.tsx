'use client';
import {useLayoutEffect, useRef} from 'react';
import {createPortal} from 'react-dom';
import {formatDate, formatTime, type DateKey} from './dates';
import theme from './theme.module.css';
import type {CalendarState} from './useCalendar';
import styles from './day-popover.module.css';

const GAP = 10;
const EDGE = 12;

/** Beside the date when there is room, otherwise on its other side, below or above it. */
function place(anchor: DOMRect, width: number, height: number) {
  const maxLeft = window.innerWidth - width - EDGE;
  const maxTop = Math.max(EDGE, window.innerHeight - height - EDGE);
  let left = anchor.right + GAP;
  if (left > maxLeft) left = anchor.left - width - GAP;
  if (left < EDGE) left = Math.max(EDGE, Math.min(anchor.left, maxLeft));
  let top = Math.min(Math.max(EDGE, anchor.top), maxTop);
  const overlaps = left < anchor.right && left + width > anchor.left && top < anchor.bottom && top + height > anchor.top;
  if (overlaps) top = anchor.bottom + GAP <= maxTop ? anchor.bottom + GAP : Math.max(EDGE, anchor.top - height - GAP);
  return {left, top};
}

/** A visual shortcut for mouse users. Clicking a date shows the same bookings in the side panel. */
export function DayPopover({calendar, day, anchor}: {calendar: CalendarState; day: DateKey; anchor: HTMLElement}) {
  const box = useRef<HTMLDivElement>(null);
  const bookings = calendar.bookingsOn(day);
  const closure = calendar.closureOn(day);
  const manyBranches = calendar.branchIds.length > 1;

  // Placed before the first paint, through the style object: the CSP allows no style attribute.
  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    const {left, top} = place(anchor.getBoundingClientRect(), element.offsetWidth, element.offsetHeight);
    element.style.left = `${left}px`;
    element.style.top = `${top}px`;
  }, [anchor]);

  return createPortal(
    <div ref={box} aria-hidden="true" data-testid="day-popover" className={`${theme.theme} ${styles.popover}`}>
      <p className={styles.title}>{formatDate(day, {day: 'numeric', month: 'long'})}, <span>{formatDate(day, {weekday: 'long'})}</span></p>
      {closure && <p className={`pt-[15px] text-[13px] ${theme.muted}`}>Closed for {closure.name}.</p>}
      {bookings.map((booking) => {
        const stylist = calendar.stylists.get(booking.stylistId);
        const branch = calendar.board.branches.find((b) => b.id === booking.branchId);
        return (
          <div key={booking.id} className={styles.row}>
            <span className={styles.avatar}>{booking.customer[0]}</span>
            <span className={styles.details}>
              <strong>{booking.customer}</strong>
              <span>{booking.service}</span>
              <small>{[stylist?.name, manyBranches && branch?.name].filter(Boolean).join(' · ')}</small>
            </span>
            <span className={styles.time}>{formatTime(booking.start)}</span>
          </div>
        );
      })}
      {bookings.length === 0 && !closure && <p className={`py-[15px] text-[13px] ${theme.muted}`}>No appointments for this date.</p>}
      <p className={styles.total}>Total bookings <strong>{bookings.length}</strong></p>
    </div>,
    document.body,
  );
}
