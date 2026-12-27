'use client';
import {startTransition, useActionState, type FormEvent} from 'react';
import {istDateTime, type Mutation, type RecordRow} from '@salon/ui';
import styles from './settings.module.css';

/**
 * Platform settings as a described form, not a table (UX plan §3.9): one labelled field each with its range and
 * what it does. The save is the shared `mutate` action bound to the one row named `platform`; it validates the
 * numbers server-side (1–60 and 1–20). Submitting from `onSubmit` keeps the typed value when a save is refused.
 */
export function SettingsForm({row, action}: {row: RecordRow; action: Mutation}) {
  const [message, submit, pending] = useActionState(action, '');
  const value = (key: string) => String(row.values[key] ?? '');
  const updatedAt = value('updated_at');
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return (
    <form action={submit} onSubmit={save} aria-label="Platform settings" className={styles.card}>
      <div>
        <h2 className={styles.cardTitle}>Booking and sign-in</h2>
        <p className="ui-muted">Rules that apply to every salon and account.</p>
      </div>
      <div className="grid gap-1">
        <label htmlFor="booking_hold_minutes" className="font-bold">Booking hold (minutes)</label>
        <span id="hold-help" className="ui-muted">How long a customer&apos;s slot is held during checkout. 1–60.</span>
        <input id="booking_hold_minutes" name="booking_hold_minutes" aria-describedby="hold-help" type="number" min={1} max={60} step={1} required defaultValue={value('booking_hold_minutes')} className="ui-chip" />
      </div>
      <div className="grid gap-1">
        <label htmlFor="max_sessions" className="font-bold">Maximum sessions per account</label>
        <span id="sessions-help" className="ui-muted">How many devices one person can stay signed in on. 1–20.</span>
        <input id="max_sessions" name="max_sessions" aria-describedby="sessions-help" type="number" min={1} max={20} step={1} required defaultValue={value('max_sessions')} className="ui-chip" />
      </div>
      <div className={styles.footer}>
        {updatedAt && <span className="ui-muted">Last changed {istDateTime(updatedAt)}</span>}
        <button disabled={pending} className={`ui-btn ui-btn-primary ${styles.save}`}>{pending ? 'Saving…' : 'Save settings'}</button>
      </div>
      <p role="status">{message}</p>
    </form>
  );
}

/** The `platform` row is missing: a database state, not an empty list. */
export function SettingsMissing() {
  return <p role="alert" className="ui-card ui-pill-bad">Platform settings have not been initialised. This needs a database fix.</p>;
}
