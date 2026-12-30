import Link from 'next/link';
import {addDays, daysBetween, plural} from '../calendar/dates';
import theme from '../calendar/theme.module.css';
import {ProblemNote} from './controls';
import {groupLeave, MAX_LEAVE_AHEAD, shortDate} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './panels.module.css';

export function LeavePanel({state}: {state: AvailabilityState}) {
  const {data, leave, leaveInvalid, stylist, today, canWrite, saving, editLeave, ready} = state;
  const days = leaveInvalid ? 0 : daysBetween(leave.from, leave.to).length;
  const latest = addDays(today, MAX_LEAVE_AHEAD);
  // Past leave is not listed, so it cannot be removed.
  const blocks = groupLeave(stylist.leave.filter((l) => l.date >= today));
  const holidays = data.closures.filter((c) => c.date >= today);

  return (
    <div className="flex flex-col gap-3.5">
      {canWrite && (
        <form noValidate onSubmit={(event) => { event.preventDefault(); state.submitLeave(); }}>
          <fieldset className={`${styles.fields} flex flex-col gap-3.5`} disabled={saving !== null}>
            <div className="grid grid-cols-2 gap-3">
              <label className={styles.stack}>First day<input type="date" className={styles.field} value={leave.from} min={today} max={latest} onChange={(e) => editLeave({from: e.target.value, to: leave.to < e.target.value ? e.target.value : leave.to})} /></label>
              <label className={styles.stack}>Last day<input type="date" className={styles.field} value={leave.to} min={leave.from} max={latest} onChange={(e) => editLeave({to: e.target.value})} /></label>
            </div>
            <label className={styles.stack}>Reason<input className={styles.field} maxLength={80} placeholder="Personal time" value={leave.reason} onChange={(e) => editLeave({reason: e.target.value})} /></label>
            {days > 0 && <p className={theme.muted}>Blocks {plural(days, 'full day')} for {stylist.name}.</p>}
            {leaveInvalid && <ProblemNote message={leaveInvalid} />}
            <button type="submit" className={`${styles.primary} ${styles.wide} self-start`} disabled={Boolean(leaveInvalid) || !ready}>{saving === 'leave' ? 'Adding…' : 'Add leave'}</button>
          </fieldset>
        </form>
      )}
      {state.problem?.scope === 'leave' && <ProblemNote {...state.problem} />}

      <div className="border-t border-[var(--color-line)] pt-4">
        <h3 className="font-[750]">Scheduled leave</h3>
        {blocks.length === 0 && <p className={`mt-2 ${theme.muted}`}>{ready ? 'No leave in the dates loaded.' : 'Loading leave…'}</p>}
        <ul>
          {blocks.map((item) => {
            const when = `${shortDate(item.from)}${item.from === item.to ? '' : ` to ${shortDate(item.to)}`}`;
            const reason = item.reason || 'Leave';
            const busy = saving === `remove:${item.from}`;
            return (
              <li key={item.from} className={styles.block}>
                <span className="min-w-0 flex-1">
                  <strong className="block [overflow-wrap:anywhere]">{reason}</strong>
                  <span className={`text-[13px] ${theme.muted}`}>{when}</span>
                </span>
                {canWrite && (
                  <button type="button" className={styles.secondary} disabled={saving !== null} aria-label={busy ? undefined : `Remove ${reason}, ${when}`} onClick={() => state.dropLeave(item)}>{busy ? 'Removing…' : 'Remove'}</button>
                )}
              </li>
            );
          })}
        </ul>
      </div>

      <div className="border-t border-[var(--color-line)] pt-4">
        <h3 className="font-[750]">Salon holidays</h3>
        {holidays.length === 0 && <p className={`mt-2 ${theme.muted}`}>No holidays in the dates loaded.</p>}
        <ul>
          {holidays.map((holiday) => (
            <li key={`${holiday.date}-${holiday.name}`} className={styles.block}>
              <span className="min-w-0 flex-1">
                <strong className="block [overflow-wrap:anywhere]">{holiday.name}</strong>
                <span className={`text-[13px] ${theme.muted}`}>{shortDate(holiday.date)}</span>
              </span>
            </li>
          ))}
        </ul>
        <Link href="/partner/holidays" className="mt-2 inline-flex min-h-11 items-center font-bold underline">Manage holidays</Link>
      </div>
    </div>
  );
}
