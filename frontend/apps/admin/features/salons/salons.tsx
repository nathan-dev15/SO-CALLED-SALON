'use client';
import {startTransition, useActionState, useEffect, useRef, type FormEvent} from 'react';
import {createSalon, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';

type SalonRow = {id: string; values: Record<string, string | number | boolean | null>};

const initial: SalonResult = {ok: false, message: ''};
const input = 'rounded border p-2';
const button = 'rounded bg-[#d9f76e] p-2 font-bold';

/** `[name, label, type]` */
const editFields = [['name', 'Salon name', 'text'], ['city', 'City', 'text'], ['area', 'Area', 'text']] as const;
const createFields = [editFields[0], ['owner_name', 'Owner name', 'text'], ['owner_email', 'Owner email', 'email'], editFields[1], editFields[2]] as const;

const value = (row: SalonRow, key: string) => String(row.values[key] ?? '');
const approvalLabels: Record<string, string> = {approved: 'Approved', pending: 'Waiting for approval'};
const ownerLabels: Record<string, string> = {invited: 'Invited, not yet accepted', active: 'Active'};

export function Salons({rows, canWrite}: {rows: SalonRow[]; canWrite: boolean}) {
  return (
    <div className="grid gap-5">
      {canWrite && (
        <SalonForm title="Add salon" fields={createFields} action={createSalon} submitLabel="Create salon" resetOnSuccess />
      )}
      {rows.length === 0 ? (
        <p>No salons yet.</p>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {rows.map((row) => <Salon key={row.id} row={row} canWrite={canWrite} />)}
        </div>
      )}
    </div>
  );
}

function Salon({row, canWrite}: {row: SalonRow; canWrite: boolean}) {
  const status = value(row, 'status');
  const owner = value(row, 'owner_status');
  const heading = `salon-${row.id}`;
  return (
    <article aria-labelledby={heading} className="grid content-start gap-3 rounded-xl border bg-white p-4">
      <h2 id={heading} className="text-xl font-bold">{value(row, 'name')}</h2>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 text-sm">
        <dt>Place</dt><dd>{[value(row, 'area'), value(row, 'city')].filter(Boolean).join(', ') || '—'}</dd>
        <dt>Owner</dt><dd className="break-all">{value(row, 'owner_name')} ({value(row, 'owner_email')})</dd>
        <dt>Salon</dt><dd>{approvalLabels[status] ?? status}</dd>
        <dt>Owner account</dt><dd>{ownerLabels[owner] ?? owner}</dd>
      </dl>
      {canWrite && (
        <>
          {(status === 'pending' || status === 'approved') && (
            <SalonButton
              action={setApproval.bind(null, row.id, status === 'pending')}
              label={status === 'pending' ? 'Approve' : 'Withdraw approval'}
            />
          )}
          {owner === 'invited' && <SalonButton action={resendInvitation.bind(null, row.id)} label="Resend invitation" />}
          <details>
            <summary className="cursor-pointer underline">Edit details</summary>
            <SalonForm title={`Edit ${value(row, 'name')}`} fields={editFields} row={row} action={updateSalon.bind(null, row.id)} submitLabel="Save" />
          </details>
        </>
      )}
    </article>
  );
}

function SalonButton({action, label}: {action: (previous: SalonResult) => Promise<SalonResult>; label: string}) {
  const [result, submit, pending] = useActionState(action, initial);
  return (
    <form action={submit} className="grid justify-items-start gap-1">
      <button disabled={pending} className={button}>{pending ? 'Working…' : label}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

type FormProps = {
  title: string;
  fields: readonly (readonly [string, string, string])[];
  action: (previous: SalonResult, form: FormData) => Promise<SalonResult>;
  submitLabel: string;
  row?: SalonRow;
  resetOnSuccess?: boolean;
};

/** The same limits as the server action. */
const maxLength = (name: string) => (name === 'owner_email' ? 254 : name === 'name' || name === 'owner_name' ? 120 : 200);

function SalonForm({title, fields, action, submitLabel, row, resetOnSuccess}: FormProps) {
  const [result, submit, pending] = useActionState(action, initial);
  const form = useRef<HTMLFormElement>(null);
  // React resets a form after its `action` runs, even when the save failed. Submitting from onSubmit avoids
  // that, so the typed values are kept; `action` stays so the form still posts before hydration.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  useEffect(() => {
    if (resetOnSuccess && !pending && result.ok) form.current?.reset();
  }, [resetOnSuccess, pending, result]);
  return (
    <form ref={form} action={submit} onSubmit={save} aria-label={title} className="mt-2 grid gap-2 rounded-xl border p-4">
      <h3 className="font-bold">{title}</h3>
      {fields.map(([name, label, type]) => (
        <label key={name} className="grid gap-1 text-sm">
          {label}
          <input name={name} type={type} required maxLength={maxLength(name)} defaultValue={row ? value(row, name) : ''} className={input} />
        </label>
      ))}
      <button disabled={pending} className={button}>{pending ? 'Saving…' : submitLabel}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
