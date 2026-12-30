import {addDays, dayNumber, daysBetween, formatDate, plural, sameMonth, weekday, weekStart, type DateKey} from '../calendar/dates';
import {cssProps} from '../calendar/css';
import {Icon} from '../calendar/icon';
import type {CalendarView} from '../calendar/useCalendar';
import {Segmented} from './controls';
import {briefTime, dayRule, isoWeekday, openSessions, rangesFromRule, WEEKDAYS, type DayRule} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './date-strip.module.css';

const VIEWS: {id: CalendarView; name: string}[] = [{id: 'Day', name: 'Day'}, {id: 'Week', name: 'Week'}, {id: 'Month', name: 'Month'}];
const FROM = 8 * 60;
const TO = 21 * 60;

function place(start: number, end: number) {
  const left = Math.max(FROM, start);
  return cssProps({left: `${((left - FROM) / (TO - FROM)) * 100}%`, width: `${(Math.max(0, Math.min(TO, end) - left) / (TO - FROM)) * 100}%`});
}

/** Gaps between the open ranges of a day. */
const breaks = (rule: DayRule) => rangesFromRule(rule).slice(1).map((next, i) => ({start: rangesFromRule(rule)[i]!.end, end: next.start}));

export function DateStrip({state}: {state: AvailabilityState}) {
  const {view, date, today, week, month, move, shift, setView, saving} = state;
  const unit = view.toLowerCase();
  const first = week[0] ?? date;
  const last = week.at(-1) ?? date;
  const lastOfMonth = month.at(-1) ?? date;
  const days = view === 'Day' ? [date] : view === 'Week' ? week : daysBetween(weekStart(month[0] ?? date), addDays(weekStart(lastOfMonth), 6));

  return (
    <section aria-label="Choose a date">
      <fieldset className={styles.strip} disabled={saving !== null}>
        <div className={styles.card}>
          <div className={styles.head}>
            <div className={styles.period}>
              <button type="button" className={styles.square} aria-label={`Previous ${unit}`} onClick={() => shift(-1)}><Icon name="left" size={16} weight={2.4} /></button>
              <button type="button" className={styles.square} aria-label={`Next ${unit}`} onClick={() => shift(1)}><Icon name="right" size={16} weight={2.4} /></button>
              <h2 aria-live="polite">
                {view === 'Month' && formatDate(date, {month: 'long', year: 'numeric'})}
                {view === 'Day' && formatDate(date, {weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'})}
                {view === 'Week' && <>{formatDate(first, {day: 'numeric', month: 'short'})} – {formatDate(last, {day: 'numeric', month: 'short'})}<span className={styles.wide}> {last.slice(0, 4)}</span></>}
              </h2>
              <button type="button" className={styles.today} onClick={() => move({date: today})}>Today</button>
            </div>
            <div className={styles.tools}>
              <input type="date" aria-label="Go to date" className={styles.date} value={date} onChange={(e) => { if (e.target.value) move({date: e.target.value}); }} />
              <Segmented label="Calendar view" options={VIEWS} value={view} onChange={setView} />
            </div>
          </div>
          <div className={styles.tiles} data-view={view}>
            {days.map((day) => <Tile key={day} state={state} day={day} />)}
          </div>
        </div>
      </fieldset>
    </section>
  );
}

function Tile({state, day}: {state: AvailabilityState; day: DateKey}) {
  const {data, date, today, stylist, view, move, ready} = state;
  // Days that share the chosen weekdays show unsaved edits, so the owner sees the result straight away.
  const edited = day === date || (state.changed && state.days.includes(isoWeekday(day)));
  const rule = edited ? state.rule : dayRule(stylist.hours, isoWeekday(day)).rule;
  const leave = ready ? stylist.leave.find((l) => l.date === day) : undefined;
  const closure = ready ? data.closures.find((c) => c.date === day) : undefined;
  const away = leave ? leave.reason || 'On leave' : closure?.name;
  const count = ready ? state.bookingsOn(day) : 0;
  const sessions = openSessions(rule);
  const kind = leave ? 'leave' : closure || !rule.enabled ? 'closed' : day === today ? 'today' : day < today ? 'past' : 'open';
  const hours = away ? [away] : !rule.enabled ? ['Closed'] : sessions.map((s) => `${briefTime(s.start)} – ${briefTime(s.end)}`);
  const label = [formatDate(day, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}), hours.join(', '), ready && plural(count, 'booking'), day === today && 'today'].filter(Boolean).join(', ');

  return (
    <button type="button" className={styles.tile} data-date={day} data-kind={kind} data-outside={view === 'Month' && !sameMonth(day, date)} aria-pressed={day === date} aria-label={label} onClick={() => move({date: day})}>
      <span className={styles.name}><strong>{dayNumber(day)}</strong>{WEEKDAYS[weekday(day)]}</span>
      <span className={styles.bar}>
        {away ? <i className={styles.blocked} ref={cssProps({left: '0', width: '100%'})} /> : rule.enabled && (
          <>
            {sessions.map((s) => <i key={s.start} className={styles.open} ref={place(s.start, s.end)} />)}
            {breaks(rule).map((s) => <i key={s.start} className={styles.break} ref={place(s.start, s.end)} />)}
          </>
        )}
      </span>
      {view !== 'Month' && <span className={styles.hours}>{hours.map((line) => <span key={line}>{line}</span>)}</span>}
      {count > 0 && <span className={styles.tag} data-busy="true">{plural(count, 'booking')}</span>}
      {(count > 0 || leave) && <span className={styles.mark} data-mark={count ? 'busy' : 'leave'} />}
    </button>
  );
}
