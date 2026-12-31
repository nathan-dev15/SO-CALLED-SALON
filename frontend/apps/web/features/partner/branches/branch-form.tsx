'use client';
import {useEffect, useRef, useState, useTransition, type FormEvent, type ReactNode} from 'react';
import {unstable_rethrow} from 'next/navigation';
import {saveBranch} from './actions';
import {LogoField} from './logo-field';
import {CHECK_FIELDS, checkBranch, type Branch, type Entry, type FieldErrors, type FieldName} from './model';
import styles from './branches.module.css';

const ORDER: FieldName[] = ['name', 'login_id', 'password', 'confirm', 'address', 'city', 'state', 'postal_code', 'phone', 'status'];

function Field({name, label, required, error, hint, wide, children}: {name: FieldName; label: string; required?: boolean; error?: string; hint?: string; wide?: boolean; children: ReactNode}) {
  return (
    <div className={wide ? `${styles.field} ${styles.wide}` : styles.field}>
      <label htmlFor={`branch-${name}`} className={styles.label}>{label}{required && <span aria-hidden="true" className={styles.required}> *</span>}</label>
      {children}
      {hint && <p className={styles.hint}>{hint}</p>}
      {error && <p id={`branch-${name}-error`} className="ui-field-error">{error}</p>}
    </div>
  );
}

function Eye({open}: {open: boolean}) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
      <circle cx="12" cy="12" r="3" />
      {!open && <path d="M3 3l18 18" />}
    </svg>
  );
}

/** Add, or edit when `branch` is given. A failed save keeps what was typed. */
export function BranchForm({branch, onSaved}: {branch?: Branch; onSaved: (message: string) => void}) {
  const form = useRef<HTMLFormElement>(null);
  const focusError = useRef(false);
  const [pending, startSaving] = useTransition();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [message, setMessage] = useState('');
  const [logo, setLogo] = useState<string>();
  const [uploading, setUploading] = useState(false);
  const [show, setShow] = useState(false);
  const saved = branch?.values;

  useEffect(() => {
    if (!focusError.current) return;
    focusError.current = false;
    const first = ORDER.find((name) => errors[name]);
    const control = first && form.current?.elements.namedItem(first);
    if (control instanceof HTMLElement) control.focus();
  }, [errors]);

  const refuse = (found: FieldErrors, why: string) => {
    focusError.current = true;
    setErrors(found);
    setMessage(why);
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (pending || uploading) return;
    const typed = Object.fromEntries(new FormData(event.currentTarget));
    const entry = Object.fromEntries(ORDER.map((name) => [name, String(typed[name] ?? '')])) as Entry;
    const found = checkBranch(entry, saved);
    if (Object.keys(found).length) return refuse(found, CHECK_FIELDS);
    setErrors({});
    setMessage('');
    startSaving(async () => {
      try {
        const result = await saveBranch(branch?.id, {...entry, ...(logo === undefined ? {} : {logo_upload_id: logo}), saved_login_id: saved?.login_id});
        if (result.ok) return onSaved(result.message);
        refuse(result.errors ?? {}, result.message);
      } catch (error) {
        unstable_rethrow(error);
        setMessage('The branch could not be saved. Check your connection and try again.');
      }
    });
  };

  const attributes = (name: FieldName) => ({
    id: `branch-${name}`,
    name,
    className: styles.input,
    'aria-invalid': errors[name] ? true : undefined,
    'aria-describedby': errors[name] ? `branch-${name}-error` : undefined,
    onChange: () => {if (errors[name]) setErrors(({[name]: _fixed, ...rest}) => rest);},
  });
  const text = (name: 'name' | 'address' | 'city' | 'state' | 'postal_code' | 'phone', label: string, extra: {wide?: boolean; type?: string; inputMode?: 'numeric'; autoComplete?: string} = {}) => {
    const {wide, ...input} = extra;
    return (
      <Field name={name} label={label} required wide={wide} error={errors[name]}>
        <input type="text" required {...input} {...attributes(name)} defaultValue={saved?.[name] ?? ''} />
      </Field>
    );
  };
  const password = (name: 'password' | 'confirm', label: string, hint?: string) => (
    <Field name={name} label={label} required={!saved} hint={hint} error={errors[name]}>
      <span className={styles.password}>
        <input type={show ? 'text' : 'password'} autoComplete="new-password" required={!saved} {...attributes(name)} />
        <button type="button" className={styles.eye} aria-pressed={show} aria-label={show ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`} onClick={() => setShow(!show)}>
          <Eye open={show} />
        </button>
      </span>
    </Field>
  );

  return (
    <form ref={form} noValidate onSubmit={submit} className={styles.form} aria-label={saved ? `Edit ${saved.name}` : 'New branch'}>
      <LogoField branch={{id: branch?.id ?? '', name: saved?.name ?? '', logo: saved?.logo_upload_id ?? ''}} choice={logo} onChoice={setLogo} onBusy={setUploading} error={errors.logo} />
      {text('name', 'Branch name', {wide: true})}
      <Field name="login_id" label="User ID" required={!saved || saved.login_id !== ''} wide error={errors.login_id} hint="The branch signs in with this.">
        <input type="text" autoComplete="off" autoCapitalize="none" spellCheck={false} {...attributes('login_id')} defaultValue={saved?.login_id ?? ''} />
      </Field>
      {password('password', saved ? 'New password' : 'Password', saved ? 'Leave empty to keep the current password.' : 'At least 8 characters.')}
      {password('confirm', 'Confirm password')}
      {text('address', 'Address', {wide: true, autoComplete: 'street-address'})}
      {text('city', 'City')}
      {text('state', 'State')}
      {text('postal_code', 'PIN code', {inputMode: 'numeric'})}
      {text('phone', 'Phone', {type: 'tel'})}
      <Field name="status" label="Status" required wide error={errors.status}>
        <select {...attributes('status')} defaultValue={saved?.status ?? 'active'}>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
      </Field>
      <p role="alert" className={`ui-field-error ${styles.wide}`}>{message}</p>
      <button type="submit" disabled={pending || uploading} className={`ui-btn ui-btn-primary ${styles.wide}`}>{pending ? 'Saving…' : 'Save branch'}</button>
    </form>
  );
}
