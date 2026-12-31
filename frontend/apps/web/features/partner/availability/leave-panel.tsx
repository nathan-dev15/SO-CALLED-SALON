import Link from 'next/link';
import {addDays, daysBetween, formatTime, plural} from '../calendar/dates';
import theme from '../calendar/theme.module.css';
import {ProblemNote, Segmented} from './controls';
import {groupLeave, MAX_LEAVE_AHEAD, MAX_REASON, shortDate, toMinutes} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './panels.module.css';

const hours = (start: number, end: number) => `${formatTime(start)} to ${formatTime(end)}`;
const range = (from: string, to: string) => `${shortDate(from)}${from === to ? '' : ` to ${shortDate(to)}`}`;

export function LeavePanel({state}: {state: AvailabilityState}) {
  const {data, block, blockInvalid, stylist, today, canWrite, saving, locked, editBlock, ready} = state;
  const days = blockInvalid ? 0 : daysBetween(block.from, block.to).length;
  const latest = addDays(today, MAX_LEAVE_AHEAD);
  // Past leave is not listed, so it cannot be removed.
  const items = [
    ...groupLeave(stylist.leave.filter((l) => l.date >= today)).map((item) => ({
      key: `leave:${item.from}`, from: item.from, title: item.reason || 'Leave', when: range(item.from, item.to), kind: ' · Full day',
      remove: () => state.dropLeave(item),
    })),
    ...state.blockGroups.map((item) => ({
      key: item.groupId, from: item.from, title: item.reason || 'Blocked', when: `${range(item.from, item.to)} · ${hours(item.start, item.end)}`, kind: '',
      remove: () => state.dropBlock(item),
    })),
  ].sort((a, b) => a.from.localeCompare(b.from));
  const holidays = data.closures.filter((c) => c.date >= today);

  return (
    <div className="flex flex-col gap-3.5">
      {canWrite && (
        <form noValidate onSubmit={(event) => { event.preventDefault(); state.submitBlock(); }}>
          <fieldset className={`${styles.fields} flex flex-col gap-3.5`} disabled={saving !== null}>
            <Segmented label="Type of block" className="w-full max-w-[360px]" options={[{id: 'day', name: 'Full day'}, {id: 'hours', name: 'Some hours'}]} value={block.allDay ? 'day' : 'hours'} onChange={(id) => editBlock({allDay: id === 'day'})} />
            <div className="grid grid-cols-2 gap-3">
              <label className={styles.stack}>First day<input type="date" className={styles.field} value={block.from} min={today} max={latest} onChange={(e) => editBlock({from: e.target.value, to: block.to < e.target.value ? e.target.value : block.to})} /></label>
              <label className={styles.stack}>Last day<input type="date" className={styles.field} value={block.to} min={block.from} max={latest} onChange={(e) => editBlock({to: e.target.value})} /></label>
              {!block.allDay && (
                <>
                  <label className={styles.stack}>From<input type="time" className={styles.field} value={block.start} onChange={(e) => editBlock({start: e.target.value})} /></label>
                  <label className={styles.stack}>To<input type="time" className={styles.field} value={block.end} onChange={(e) => editBlock({end: e.target.value})} /></label>
                </>
              )}
            </div>
            <label className={styles.stack}>Reason<input className={styles.field} maxLength={MAX_REASON} placeholder="Personal time" value={block.reason} onChange={(e) => editBlock({reason: e.target.value})} /></label>
            {days > 0 && (
              <p className={theme.muted}>
                {block.allDay
                  ? `Blocks ${plural(days, 'full day')} for ${stylist.name}.`
                  : `Blocks ${hours(toMinutes(block.start), toMinutes(block.end))} ${days > 1 ? `on each of ${days} days` : `on ${shortDate(block.from)}`} for ${stylist.name}.`}
              </p>
            )}
            {blockInvalid && <ProblemNote message={blockInvalid} />}
            <button type="submit" className={`${styles.primary} ${styles.wide} self-start`} disabled={Boolean(blockInvalid) || !ready || locked}>{saving === 'leave' ? 'Blocking…' : 'Block this time'}</button>
          </fieldset>
        </form>
      )}
      {state.problem?.scope === 'leave' && <ProblemNote {...state.problem} />}

      <div className="border-t border-[var(--color-line)] pt-4">
        <h3 className="font-[750]">Scheduled blocks</h3>
        {items.length === 0 && <p className={`mt-2 ${theme.muted}`}>{ready ? 'No leave or blocks in the dates loaded.' : 'Loading leave…'}</p>}
        <ul>
          {items.map((item) => {
            const busy = saving === `remove:${item.key}`;
            return (
              <li key={item.key} className={styles.block}>
                <span className="min-w-0 flex-1">
                  <strong className="block [overflow-wrap:anywhere]">{item.title}</strong>
                  <span className={`text-[13px] ${theme.muted}`}>{item.when}{item.kind}</span>
                </span>
                {canWrite && (
                  <button type="button" className={styles.secondary} disabled={locked} aria-label={busy ? undefined : `Remove ${item.title}, ${item.when}`} onClick={item.remove}>{busy ? 'Removing…' : 'Remove'}</button>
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
