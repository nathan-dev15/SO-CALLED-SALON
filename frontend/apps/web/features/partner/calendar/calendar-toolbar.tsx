'use client';
import {formatDate} from './dates';
import {Icon} from './icon';
import theme from './theme.module.css';
import type {CalendarState, CalendarView} from './useCalendar';
import styles from './calendar-toolbar.module.css';

const VIEWS: CalendarView[] = ['Month', 'Week', 'Day'];

function periodTitle({view, date, range}: CalendarState) {
  if (view === 'Month') return formatDate(date, {month: 'long', year: 'numeric'});
  if (view === 'Day') return formatDate(date, {weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'});
  const first = range[0] ?? date;
  const last = range.at(-1) ?? date;
  return `${formatDate(first, {day: 'numeric', month: 'short'})} – ${formatDate(last, {day: 'numeric', month: 'short', year: 'numeric'})}`;
}

export function CalendarToolbar({calendar}: {calendar: CalendarState}) {
  const {view, team, stylistId, today, shift, select, setView, pickStylist, tone} = calendar;
  const unit = view.toLowerCase();
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-[18px] gap-y-3">
      <div className={`flex flex-wrap items-center gap-1.5 ${styles.dates}`}>
        <button type="button" className={styles.square} aria-label={`Previous ${unit}`} onClick={() => shift(-1)}><Icon name="left" size={16} weight={2.4} /></button>
        <button type="button" className={styles.square} aria-label={`Next ${unit}`} onClick={() => shift(1)}><Icon name="right" size={16} weight={2.4} /></button>
        <h2 aria-live="polite" className={styles.period}>{periodTitle(calendar)}</h2>
        <button type="button" className={styles.today} onClick={() => select(today)}>Today</button>
      </div>
      <div role="group" aria-label="Stylist" className={styles.people}>
        <button type="button" className={styles.person} aria-pressed={stylistId === null} onClick={() => pickStylist(null)}>
          <span aria-hidden="true" className={theme.everyone}>{team.length}</span>All stylists
        </button>
        {team.map((stylist) => (
          <button key={stylist.id} type="button" className={styles.person} aria-pressed={stylistId === stylist.id} onClick={() => pickStylist(stylist.id)}>
            <span aria-hidden="true" className={tone(stylist.id)}>{stylist.name[0]}</span>{stylist.name}
          </button>
        ))}
      </div>
      <div role="group" aria-label="Calendar view" className={styles.views}>
        {VIEWS.map((name) => (
          <button key={name} type="button" aria-pressed={view === name} onClick={() => setView(name)}>{name}</button>
        ))}
      </div>
    </div>
  );
}
