'use client';
import {startTransition, useActionState, useState, type FormEvent, type ReactNode} from 'react';
import {Drawer, istDateTime, type Mutation, type RecordRow} from '@salon/ui';
import styles from './settings.module.css';

const RULES = [
  {key: 'booking_hold_minutes', name: 'Booking hold', unit: 'minutes', label: 'Booking hold (minutes)', max: 60, help: 'How long a customer’s slot is held during checkout. 1–60.'},
  {key: 'max_sessions', name: 'Maximum sessions per account', unit: 'devices', label: 'Maximum sessions per account', max: 20, help: 'How many devices one person can stay signed in on. 1–20.'},
] as const;
type Rule = (typeof RULES)[number];

/**
 * The platform rules, one row each, edited in a pop-up. The save is the shared `mutate` action bound to the one row
 * named `platform`; it needs both numbers, so the one not being edited goes along as a hidden field.
 */
export function SettingsRules({row, action, canWrite, waiver}: {row: RecordRow; action: Mutation; canWrite: boolean; waiver?: ReactNode}) {
  const value = (key: string) => String(row.values[key] ?? '');
  const updatedAt = value('updated_at');
  return (
    <section className={styles.card} aria-labelledby="rules-title">
      <div>
        <h2 id="rules-title" className={styles.cardTitle}>Booking and sign-in</h2>
        <p className="ui-muted">Rules that apply to every salon and account.</p>
      </div>
      <ul className={styles.rows}>
        {RULES.map((rule) => (
          <SettingRow key={rule.key} name={rule.name} value={`${value(rule.key)} ${rule.unit}`}>
            {canWrite && <RuleDialog rule={rule} other={RULES.find((r) => r !== rule)!} row={row} action={action} />}
          </SettingRow>
        ))}
        {waiver}
        <SettingRow name="Online payments" value="Disabled" />
      </ul>
      {updatedAt && <p className="ui-muted">Last changed {istDateTime(updatedAt)}</p>}
    </section>
  );
}

export function SettingRow({name, value, children}: {name: string; value: string; children?: ReactNode}) {
  return (
    <li className={styles.row}>
      <div>
        <strong>{name}</strong>
        <span>Platform setting</span>
      </div>
      <b>{value}</b>
      <div className={styles.rowAction}>{children}</div>
    </li>
  );
}

function RuleDialog({rule, other, row, action}: {rule: Rule; other: Rule; row: RecordRow; action: Mutation}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" aria-label={`Edit ${rule.name}`} onClick={() => setOpen(true)}>Edit</button>
      <Drawer className="ui-modal" open={open} title={rule.name} onClose={() => setOpen(false)}>
        <RuleForm rule={rule} other={other} row={row} action={action} onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function RuleForm({rule, other, row, action, onCancel}: {rule: Rule; other: Rule; row: RecordRow; action: Mutation; onCancel: () => void}) {
  const [message, submit, pending] = useActionState(action, '');
  // Submitting from onSubmit keeps the typed value when a save is refused.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return (
    <form action={submit} onSubmit={save} aria-label={rule.name} className="grid gap-3">
      <label className="grid gap-1 text-sm font-bold">{rule.label}
        <input name={rule.key} aria-describedby={`${rule.key}-help`} type="number" min={1} max={rule.max} step={1} required defaultValue={String(row.values[rule.key] ?? '')} className="ui-chip" />
      </label>
      <p id={`${rule.key}-help`} className="ui-muted">{rule.help}</p>
      <input type="hidden" name={other.key} value={String(row.values[other.key] ?? '')} />
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{message === 'Saved.' ? 'Close' : 'Cancel'}</button>
        <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save'}</button>
      </div>
      <p role="status">{message}</p>
    </form>
  );
}

/** The `platform` row is missing: a database state, not an empty list. */
export function SettingsMissing() {
  return <p role="alert" className="ui-card ui-pill-bad">Platform settings have not been initialised. This needs a database fix.</p>;
}
