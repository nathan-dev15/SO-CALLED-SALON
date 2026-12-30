'use client';
import {useEffect, useRef, useState} from 'react';
import {dayNumber, formatDate, plural, weekday, type DateKey} from './dates';
import {DayPopover} from './day-popover';
import {Icon} from './icon';
import type {CalendarState} from './useCalendar';
import styles from './month-grid.module.css';

const HEADS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const HOVER_DELAY = 240;

export function MonthGrid({calendar}: {calendar: CalendarState}) {
  const {range, today, date, ready, select, bookingsOn, isLeave, closureOn} = calendar;
  const [hover, setHover] = useState<{day: DateKey; anchor: HTMLElement} | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const hide = () => {
    if (timer.current) clearTimeout(timer.current);
    setHover(null);
  };
  useEffect(() => {
    // The pop-up is placed against the window, so scrolling closes it.
    const close = () => {
      if (timer.current) clearTimeout(timer.current);
      setHover(null);
    };
    window.addEventListener('scroll', close, {passive: true});
    return () => {
      window.removeEventListener('scroll', close);
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  return (
    <>
      <div className={styles.grid}>
        {HEADS.map((head) => <div key={head} className={styles.head}>{head}</div>)}
        {range.map((day, index) => {
          const count = bookingsOn(day).length;
          const closure = closureOn(day);
          const leave = !closure && isLeave(day);
          const state = leave ? 'leave' : day === today ? 'today' : day < today ? 'past' : 'future';
          const label = [formatDate(day, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}), ready && plural(count, 'booking'), day === today && 'today', leave && 'leave', closure && `closed for ${closure.name}`].filter(Boolean).join(', ');
          return (
            <button
              key={day}
              type="button"
              className={styles.day}
              data-column={index === 0 ? weekday(day) + 1 : undefined}
              data-date={day}
              data-state={state}
              data-past={day < today}
              data-busy={count > 0}
              data-closed={Boolean(closure)}
              aria-label={label}
              aria-pressed={day === date}
              onClick={() => { hide(); select(day); }}
              onPointerEnter={(event) => {
                if (event.pointerType !== 'mouse' || !ready) return;
                const anchor = event.currentTarget;
                if (timer.current) clearTimeout(timer.current);
                timer.current = setTimeout(() => setHover({day, anchor}), HOVER_DELAY);
              }}
              onPointerLeave={hide}
            >
              <span className={styles.number}>{dayNumber(day)}</span>
              <span className={styles.dot} />
              {count > 0 ? (
                <span className={styles.count}><Icon name="scissors" size={13} className="rotate-90" />{count}</span>
              ) : closure ? (
                <span className={styles.count}>Closed</span>
              ) : leave ? (
                <span className={styles.count}>Leave</span>
              ) : null}
            </button>
          );
        })}
      </div>
      {hover && ready && <DayPopover key={hover.day} calendar={calendar} day={hover.day} anchor={hover.anchor} />}
    </>
  );
}
