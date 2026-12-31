'use client';
import {useEffect, useState} from 'react';
import {availableDates} from './actions';
import {formatDay, formatDayLong} from './date';
import type {DateList, DatesRequest} from './model';

/** Waits this long after the last change, so choosing three services asks once. */
const PAUSE_MS = 300;
type Answer = {key: string; data: DateList | null; error: string};

/**
 * The dates the server says can be booked for this choice. `paused`: a hold is open, so nothing is asked.
 * An answer to an older choice is dropped. The dates are asked for again on return to the page, because
 * they may have filled up, or new ones may have opened, while it was away.
 */
export function useAvailableDates(request: DatesRequest, paused: boolean) {
  const key = request.service_ids.length ? JSON.stringify(request) : '';
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [round, setRound] = useState(0);
  const reload = () => setRound((n) => n + 1);

  useEffect(() => {
    if (!key || paused) return;
    let stale = false;
    const keep = (data: DateList | null, error: string) => {
      if (!stale) setAnswer({key, data, error});
    };
    const timer = setTimeout(() => {
      availableDates(JSON.parse(key)).then(
        (result) => (result.ok ? keep(result.data, '') : keep(null, result.error)),
        () => keep(null, 'Free dates could not be loaded. Check your connection.'),
      );
    }, PAUSE_MS);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [key, paused, round]);

  useEffect(() => {
    const back = () => {
      if (document.visibilityState === 'visible') reload();
    };
    document.addEventListener('visibilitychange', back);
    return () => document.removeEventListener('visibilitychange', back);
  }, []);

  const current = answer?.key === key ? answer : null;
  return {chosen: key !== '', list: current?.data ?? null, error: current?.error ?? '', reload};
}

export function DateListField({dates, value, onPick}: {dates: ReturnType<typeof useAvailableDates>; value: string; onPick: (date: string) => void}) {
  const {chosen, list, error, reload} = dates;
  const next = list?.next_opening ? formatDayLong(list.next_opening) : '';
  return (
    <div role="group" aria-labelledby="booking-date" className="space-y-2">
      <p id="booking-date">Date</p>
      {!chosen && <p className="text-sm">Choose a service to see free dates.</p>}
      {chosen && !list && !error && <p role="status" className="text-sm">Loading free dates…</p>}
      {error && (
        <p role="alert" className="text-sm">
          {error} <button type="button" className="min-h-11 px-2 font-bold underline" onClick={reload}>Try again</button>
        </p>
      )}
      {list && value && !list.dates.includes(value) && (
        <p role="alert" className="text-sm font-semibold">{`${formatDay(value)} is no longer free. Choose another date.`}</p>
      )}
      {list && list.dates.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {list.dates.map((date) => (
            <button
              key={date}
              type="button"
              aria-pressed={date === value}
              className="min-h-11 rounded border bg-white px-3 aria-pressed:border-black aria-pressed:bg-[#d9f76e] aria-pressed:font-bold"
              onClick={() => onPick(date)}
            >
              {formatDay(date)}
            </button>
          ))}
        </div>
      )}
      {list && list.dates.length === 0 && <p className="text-sm">{`No free dates right now.${next && ` New dates open on ${next}.`}`}</p>}
      {list && list.dates.length > 0 && next && <p className="text-sm">{`More dates open on ${next}.`}</p>}
    </div>
  );
}
