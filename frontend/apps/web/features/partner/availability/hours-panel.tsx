import {formatDate} from '../calendar/dates';
import theme from '../calendar/theme.module.css';
import {Chip, ProblemNote, Switch} from './controls';
import {DayTimeline} from './day-timeline';
import {shortDate, INTERVALS, isoWeekday, SESSIONS, WEEKDAYS, type Scope} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './panels.module.css';

export function HoursPanel({state}: {state: AvailabilityState}) {
  const {rule, editRule, dirty, canWrite, saving, locked, stylist, date, today, ready} = state;
  const onLeave = stylist.leave.some((l) => l.date === date);
  return (
    <form noValidate onSubmit={(event) => { event.preventDefault(); void state.save(); }}>
      <DayTimeline state={state} />
      <fieldset className={styles.fields} disabled={!canWrite || saving !== null}>
        <div className={styles.row}>
          <Switch id="open-day" checked={rule.enabled} onChange={() => editRule({enabled: !rule.enabled})} />
          <label htmlFor="open-day" className={styles.label}>Open for bookings<small>{rule.enabled ? 'Customers can book this day.' : 'The day is closed to customers.'}</small></label>
        </div>
        {SESSIONS.map(({key, name}) => {
          const session = rule[key];
          return (
            <div key={key} className={styles.row} data-off={!rule.enabled}>
              <Switch id={`session-${key}`} checked={session.on} disabled={!rule.enabled} onChange={() => editRule({[key]: {...session, on: !session.on}})} />
              <label htmlFor={`session-${key}`} className={styles.label}>{name}</label>
              {session.on ? (
                <span className={styles.times}>
                  <input type="time" aria-label={`${name} from`} className={styles.field} value={session.start} disabled={!rule.enabled} onChange={(e) => editRule({[key]: {...session, start: e.target.value}})} />
                  <span className={theme.muted}>to</span>
                  <input type="time" aria-label={`${name} to`} className={styles.field} value={session.end} disabled={!rule.enabled} onChange={(e) => editRule({[key]: {...session, end: e.target.value}})} />
                </span>
              ) : <span className={`text-[13px] ${theme.muted}`}>Off</span>}
            </div>
          );
        })}
        {state.extraBreaks && (
          <p className={styles.note}>This day has more breaks than this screen can edit. Saving it replaces them with the ones shown here.</p>
        )}
        <div className={`${styles.row} flex-wrap py-3`}>
          <p className={styles.label}>A slot can start every<small>Applies to every day for {stylist.name}. Service length is checked separately.</small></p>
          <div role="group" aria-label="Slot start interval" className="flex flex-wrap gap-1.5">
            {INTERVALS.map((minutes) => <Chip key={minutes} pressed={state.interval === minutes} onClick={() => state.pickInterval(minutes)}>{minutes} min</Chip>)}
          </div>
        </div>
        {onLeave && <p className={styles.note}>{stylist.name} is on leave on this date. Remove the leave under “Leave and blocks” to open it.</p>}
        {state.hasOwnHours && (
          <div className={styles.note}>
            This date has its own hours.
            {canWrite && <button type="button" className={styles.secondary} disabled={dirty || !ready || locked || date < today} onClick={state.resetDate}>{saving === 'reset' ? 'Saving…' : 'Reset to weekly schedule'}</button>}
          </div>
        )}
        <div className={styles.note}>
          {stylist.ownHours ? `${stylist.name} has their own weekly hours.` : `${stylist.name} follows the salon’s hours.`}
          {canWrite && stylist.ownHours && (
            <button type="button" className={styles.secondary} disabled={dirty || !ready || locked} onClick={state.resetToSalonHours}>{saving === 'salon' ? 'Saving…' : 'Use salon hours'}</button>
          )}
        </div>
        {state.invalid && <div className="mt-3"><ProblemNote message={state.invalid} /></div>}
        {state.problem?.scope === 'hours' && <div className="mt-3"><ProblemNote {...state.problem} /></div>}
        {canWrite && (
          <div className={styles.footer}>
            <SaveScope state={state} />
            <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2.5">
              <span className={theme.muted}>{state.summary}</span>
              <span className="flex gap-2">
                {(dirty || state.intervalDirty) && <button type="button" className={styles.secondary} onClick={state.discard}>Discard</button>}
                <button type="submit" className={styles.primary} disabled={!state.canSave}>{saving === 'hours' ? 'Saving…' : 'Save availability'}</button>
              </span>
            </div>
          </div>
        )}
      </fieldset>
      <p className="sr-only">{`Editing ${shortDate(date)}, a ${WEEKDAYS[isoWeekday(date) - 1]}.`}</p>
    </form>
  );
}

/** Where the hours apply. Used in the desktop footer and in the phone sheet. */
export function SaveScope({state}: {state: AvailabilityState}) {
  const {date, week, scope, scopeDays} = state;
  const day = (key: string | undefined) => (key ? formatDate(key, {day: 'numeric', month: 'short'}) : '');
  const options: {id: Scope; name: string; note: string}[] = [
    {id: 'date', name: 'This date', note: shortDate(date)},
    {id: 'week', name: 'This week', note: `${day(week[0])} – ${day(week.at(-1))}`},
    {id: 'month', name: 'This month', note: formatDate(date, {month: 'long', year: 'numeric'})},
    {id: 'weekly', name: 'Every week', note: 'The regular schedule'},
  ];
  return (
    <>
      <p className={styles.caption}>Apply these hours to</p>
      <div role="group" aria-label="Apply changes to" className="grid grid-cols-2 gap-2">
        {options.map((option) => (
          <Chip key={option.id} pressed={scope === option.id} onClick={() => state.setScope(option.id)} className="py-2 text-left leading-[1.35]">
            {option.name} <span className={`block text-xs font-medium ${theme.muted}`}>{option.note}</span>
          </Chip>
        ))}
      </div>
      {scope !== 'date' && (
        <div className="mt-3">
          <p className={styles.caption}>On these weekdays</p>
          <div role="group" aria-label="Weekdays" className="grid grid-cols-7 gap-1.5">
            {WEEKDAYS.map((name, i) => <Chip key={name} pressed={scopeDays.includes(i + 1)} onClick={() => state.toggleDay(i + 1)} className={styles.tight}>{name}</Chip>)}
          </div>
          <p className={`mt-2 text-[13px] ${theme.muted}`}>{scope === 'weekly' ? 'Dates with their own hours keep them.' : 'Only today and later dates are changed.'}</p>
        </div>
      )}
    </>
  );
}
