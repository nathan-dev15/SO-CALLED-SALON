'use client';
import {useId, useRef, useState, useTransition} from 'react';
import {addDayOffAction, removeDayOffAction} from './day-off-actions';
import {NOTE_MAX, formatDate, type DayOff, type Outcome} from './day-off-model';

const control = 'min-h-11 w-full rounded border border-[#20231f]/40 bg-white px-3 py-2';
const button = 'min-h-11 min-w-11 rounded px-4 py-2 font-bold';

/** Add, list and remove days off for one stylist. `stylistId` is absent when stylists manage their own. */
export function DayOffManager({stylistId, days, today}: {stylistId?: string; days: DayOff[]; today: string}) {
  const ids = useId();
  const [date, setDate] = useState('');
  const [note, setNote] = useState('');
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [pending, start] = useTransition();

  // Set in the press itself, so a second press in the same tick sends nothing.
  const sending = useRef(false);

  const run = (action: () => Promise<Outcome>, done?: () => void) => {
    if (sending.current) return;
    sending.current = true;
    start(async () => {
      setOutcome(null);
      try {
        const result = await action();
        setOutcome(result);
        if (result.ok) done?.();
      } catch {
        setOutcome({ok: false, message: 'Service unavailable.'});
      } finally {
        sending.current = false;
      }
    });
  };

  return (
    <div className="grid gap-6">
      <form
        aria-label="Add a day off"
        className="grid max-w-2xl gap-3 rounded-xl border bg-white p-4 md:grid-cols-[12rem_1fr_auto] md:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          run(() => addDayOffAction(stylistId, date, note), () => { setDate(''); setNote(''); });
        }}
      >
        <div className="grid gap-1">
          <label htmlFor={`${ids}-date`} className="font-bold">Date</label>
          <input id={`${ids}-date`} type="date" required min={today} value={date} onChange={(event) => setDate(event.target.value)} className={control} />
        </div>
        <div className="grid gap-1">
          <label htmlFor={`${ids}-note`} className="font-bold">Note (optional)</label>
          <input id={`${ids}-note`} type="text" maxLength={NOTE_MAX} value={note} onChange={(event) => setNote(event.target.value)} className={control} />
        </div>
        <button type="submit" disabled={pending} className={`${button} bg-[#d9f76e] text-[#20231f]`}>{pending ? 'Saving…' : 'Add day off'}</button>
      </form>

      <p role={outcome?.ok === false ? 'alert' : 'status'} className={outcome?.ok === false ? 'max-w-2xl rounded border border-red-700 bg-red-50 p-3 text-red-900' : 'min-h-6'}>
        {outcome?.message ?? ''}
      </p>

      {days.length === 0 ? (
        <p>No days off scheduled.</p>
      ) : (
        <ul aria-label="Scheduled days off" className="grid max-w-2xl gap-2">
          {days.map((day) => (
            <li key={day.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-white p-3">
              <div className="min-w-0 break-words">
                <strong>{formatDate(day.date)}</strong>
                {day.note && <p className="break-words text-sm">{day.note}</p>}
              </div>
              <button
                type="button"
                disabled={pending}
                aria-label={`Remove day off on ${formatDate(day.date)}`}
                className={`${button} border`}
                onClick={() => run(() => removeDayOffAction(stylistId, day.id))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
