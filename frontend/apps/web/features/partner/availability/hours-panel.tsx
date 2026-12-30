import theme from '../calendar/theme.module.css';
import {Chip, ProblemNote, Switch} from './controls';
import {DayTimeline} from './day-timeline';
import {isoWeekday, SESSIONS, WEEKDAYS} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './panels.module.css';

const names = (days: number[]) => (days.length === 7 ? 'day' : days.map((d) => WEEKDAYS[d - 1]).join(', '));

export function HoursPanel({state}: {state: AvailabilityState}) {
  const {rule, editRule, dirty, changed, canWrite, saving, stylist, date, days} = state;
  return (
    <form noValidate onSubmit={(event) => { event.preventDefault(); void state.save(); }}>
      <DayTimeline state={state} />
      <fieldset className={styles.fields} disabled={!canWrite || saving !== null}>
        <div className={styles.row}>
          <Switch id="open-day" checked={rule.enabled} onChange={() => editRule({enabled: !rule.enabled})} />
          <label htmlFor="open-day" className={styles.label}>Open for bookings<small>{rule.enabled ? 'Customers can book this weekday.' : 'This weekday is closed to customers.'}</small></label>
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
          <p className={styles.note}>This weekday has more breaks than this screen can edit. Saving it replaces them with the ones shown here.</p>
        )}
        <div className={styles.note}>
          {stylist.ownHours ? `${stylist.name} has their own weekly hours.` : `${stylist.name} follows the salon’s hours.`}
          {canWrite && stylist.ownHours && (
            <button type="button" className={styles.secondary} disabled={dirty || !state.ready} onClick={state.resetToSalonHours}>{saving === 'salon' ? 'Saving…' : 'Use salon hours'}</button>
          )}
        </div>
        {state.invalid && <div className="mt-3"><ProblemNote message={state.invalid} /></div>}
        {state.problem?.scope === 'hours' && <div className="mt-3"><ProblemNote {...state.problem} /></div>}
        {canWrite && (
          <div className={styles.footer}>
            <SaveScope state={state} />
            <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2.5">
              <span className={theme.muted}>{changed || dirty ? `Changes every ${names(days)}.` : 'No changes yet.'}</span>
              <span className="flex gap-2">
                {(dirty || changed) && <button type="button" className={styles.secondary} onClick={state.discard}>Discard</button>}
                <button type="submit" className={styles.primary} disabled={!state.canSave}>{saving === 'hours' ? 'Saving…' : 'Save availability'}</button>
              </span>
            </div>
          </div>
        )}
      </fieldset>
      <p className="sr-only">{`Editing the weekly hours for ${WEEKDAYS[isoWeekday(date) - 1]}.`}</p>
    </form>
  );
}

/** The weekdays the hours apply to. Used in the desktop footer and in the phone sheet. */
export function SaveScope({state}: {state: AvailabilityState}) {
  return (
    <>
      <p className={styles.caption}>Apply these hours every week on</p>
      <div role="group" aria-label="Weekdays" className="grid grid-cols-7 gap-1.5">
        {WEEKDAYS.map((name, i) => <Chip key={name} pressed={state.days.includes(i + 1)} onClick={() => state.toggleDay(i + 1)} className={styles.tight}>{name}</Chip>)}
      </div>
    </>
  );
}
