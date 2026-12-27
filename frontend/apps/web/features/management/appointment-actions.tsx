'use client';
import {useState, useTransition} from 'react';
import {markAppointmentStatus} from './actions';

const btn = 'min-h-11 rounded border px-3 py-2 text-sm disabled:opacity-50';

type Row = {id: string; values: Record<string, string | number | boolean | null>};

export function isConfirmedAndPast(row: Row): boolean {
  if (row.values.status !== 'confirmed') return false;
  const endsAt = row.values.ends_at;
  if (typeof endsAt !== 'string') return false;
  return new Date(endsAt) <= new Date();
}

function AppointmentActionRow({row}: {row: Row}) {
  const [message, setMessage] = useState('');
  const [pending, start] = useTransition();

  const mark = (status: 'completed' | 'no_show') =>
    start(async () => {
      setMessage('');
      try {
        setMessage(await markAppointmentStatus(row.id, status));
      } catch {
        setMessage('Service unavailable.');
      }
    });

  return (
    <div className="rounded-xl border bg-white p-4 text-sm">
      <p className="mb-2 font-medium">
        {String(row.values.customer_name ?? '—')} · {String(row.values.stylist_name ?? '—')} ·{' '}
        {String(row.values.starts_at ?? '').replace('T', ' ').slice(0, 16)}
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={pending}
          className={btn}
          onClick={() => mark('completed')}
        >
          {pending ? 'Saving…' : 'Mark complete'}
        </button>
        <button
          type="button"
          disabled={pending}
          className={btn}
          onClick={() => mark('no_show')}
        >
          {pending ? 'Saving…' : 'No show'}
        </button>
      </div>
      {message && <p role="status" className="mt-2 text-sm">{message}</p>}
    </div>
  );
}

/** Renders status-update actions for every confirmed, past appointment in the list. */
export function AppointmentActions({rows}: {rows: Row[]}) {
  const actionable = rows.filter(isConfirmedAndPast);
  if (actionable.length === 0) return null;
  return (
    <section aria-label="Mark appointment outcome" className="mt-6">
      <h2 className="mb-3 text-xl font-semibold">Mark outcome</h2>
      <div className="grid gap-3 md:grid-cols-2">
        {actionable.map(row => (
          <AppointmentActionRow key={row.id} row={row} />
        ))}
      </div>
    </section>
  );
}

const outcomeBtn = 'ui-btn ui-btn-outline';

/** The Mark complete / No show buttons for one appointment, for the redesigned owner table. */
export function OutcomeButtons({id}: {id: string}) {
  const [message, setMessage] = useState('');
  const [pending, start] = useTransition();
  const mark = (status: 'completed' | 'no_show') =>
    start(async () => {
      setMessage('');
      try {
        setMessage(await markAppointmentStatus(id, status));
      } catch {
        setMessage('Service unavailable.');
      }
    });
  return (
    <div className="grid justify-items-end gap-2">
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" disabled={pending} className={outcomeBtn} onClick={() => mark('completed')}>{pending ? 'Saving…' : 'Mark complete'}</button>
        <button type="button" disabled={pending} className={outcomeBtn} onClick={() => mark('no_show')}>{pending ? 'Saving…' : 'No show'}</button>
      </div>
      {message && <p role="status" className="text-sm">{message}</p>}
    </div>
  );
}
