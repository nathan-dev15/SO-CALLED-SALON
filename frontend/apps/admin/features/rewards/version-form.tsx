'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import type {ActionResult, RecordRow} from '@salon/ui';
import styles from './versions.module.css';

export type NumberField = {name: string; label: string; min: string; max?: string; step: string};
export type Save = (previous: ActionResult, form: FormData) => Promise<ActionResult>;

const initial: ActionResult = {ok: false, message: ''};

/** A new draft (the fields start from the active version) or the edit of one. */
export function VersionForm({label, fields, values, save, submitLabel, onCancel}: {
  label: string;
  fields: readonly NumberField[];
  values: RecordRow['values'] | undefined;
  save: Save;
  submitLabel: string;
  onCancel?: () => void;
}) {
  const [result, submit, pending] = useActionState(save, initial);
  // What is on screen has been saved: a second press would add the same draft again.
  const [saved, setSaved] = useState<ActionResult | null>(null);
  const [edited, setEdited] = useState<ActionResult | null>(null);
  if (result.ok && saved !== result) setSaved(result);
  const unchanged = saved !== null && edited !== saved;
  // Submitting from onSubmit keeps the typed values when a save fails.
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return (
    <form action={submit} onSubmit={send} onChange={() => setEdited(saved)} aria-label={label} className="grid gap-3">
      <div className={styles.fields}>
        {fields.map(({name, label: text, min, max, step}) => (
          <label key={name} className="grid gap-1 text-sm">
            {text}
            <input name={name} type="number" min={min} max={max} step={step} required defaultValue={String(values?.[name] ?? '')} className="ui-chip" />
          </label>
        ))}
      </div>
      <div className={styles.buttons}>
        {onCancel && <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{unchanged ? 'Close' : 'Cancel'}</button>}
        <button disabled={pending || unchanged} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : submitLabel}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}
