'use client';
import {useState, useTransition, type FormEvent} from 'react';
import Link from 'next/link';
import {unstable_rethrow} from 'next/navigation';
import {Drawer} from '@salon/ui/drawer';
import type {RecordRow} from '@salon/ui/table';
import {saveStylist, type StylistErrors} from './actions';
import {BranchSelect} from './branch-select';
import type {BranchOption} from './options';
import styles from '../branches/branches.module.css';

type Props = {
  branches: BranchOption[];
  /** A branch login's own branch, which it cannot change. */
  locked?: string;
  row?: RecordRow;
};

function StylistForm({branches, locked, row, onSaved}: Props & {onSaved: (message: string) => void}) {
  const [pending, startSaving] = useTransition();
  const [errors, setErrors] = useState<StylistErrors>({});
  const [message, setMessage] = useState('');
  const saved = String(row?.values.branch ?? '');
  const current = locked ?? saved;
  // The API takes a branch by name. A stylist may still be at a branch that is now inactive.
  const names = branches.map((branch) => branch.label);
  const choices = (current && !names.includes(current) ? [current, ...names] : names).map((name) => ({value: name, label: name}));

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (pending) return;
    const entry = Object.fromEntries(new FormData(event.currentTarget));
    setErrors({});
    setMessage('');
    startSaving(async () => {
      try {
        const result = await saveStylist(row?.id, entry);
        if (result.ok) return onSaved(result.message);
        setErrors(result.errors ?? {});
        setMessage(result.message);
      } catch (error) {
        unstable_rethrow(error);
        setMessage('The stylist could not be saved. Check your connection and try again.');
      }
    });
  };
  const input = (name: 'name' | 'email', label: string) => (
    <div className={`${styles.field} ${styles.wide}`}>
      <label htmlFor={`stylist-${name}`} className={styles.label}>{label}<span aria-hidden="true" className={styles.required}> *</span></label>
      <input id={`stylist-${name}`} name={name} type={name === 'email' ? 'email' : 'text'} required className={styles.input}
        defaultValue={String(row?.values[name] ?? '')} aria-invalid={errors[name] ? true : undefined} aria-describedby={errors[name] ? `stylist-${name}-error` : undefined} />
      {errors[name] && <p id={`stylist-${name}-error`} className="ui-field-error">{errors[name]}</p>}
    </div>
  );

  return (
    <form noValidate onSubmit={submit} className={styles.form} aria-label={row ? 'Edit stylist' : 'New stylist'}>
      {input('name', 'Name')}
      {input('email', 'Email')}
      <div className={styles.wide}>
        <BranchSelect name="branch" label="Branch" placeholder="Search branches" choices={choices} defaultValue={current} required locked={locked !== undefined} error={errors.branch} />
        {choices.length === 0 && <p className={styles.hint}>You have no active branch yet. <Link href="/partner/branches" className="underline">Add a branch</Link> first.</p>}
      </div>
      <p role="alert" className={`ui-field-error ${styles.wide}`}>{message}</p>
      <button type="submit" disabled={pending} className={`ui-btn ui-btn-primary ${styles.wide}`}>{pending ? 'Saving…' : 'Save stylist'}</button>
    </form>
  );
}

export function AddStylist(props: Omit<Props, 'row'>) {
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState('');
  return (
    <div className={styles.add}>
      <button type="button" className="ui-btn ui-btn-primary" onClick={() => {setDone(''); setOpen(true);}}>Add stylist</button>
      <p role="status" className={styles.success}>{done}</p>
      <Drawer open={open} title="Add stylist" onClose={() => setOpen(false)}>
        <StylistForm {...props} onSaved={(message) => {setDone(message); setOpen(false);}} />
      </Drawer>
    </div>
  );
}

export function EditStylist(props: Props & {row: RecordRow}) {
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState('');
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => {setDone(''); setOpen(true);}}>Edit</button>
      <p role="status" className={styles.success}>{done}</p>
      <Drawer open={open} title="Edit stylist" onClose={() => setOpen(false)}>
        <StylistForm {...props} onSaved={(message) => {setDone(message); setOpen(false);}} />
      </Drawer>
    </>
  );
}
