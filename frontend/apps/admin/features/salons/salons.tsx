'use client';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent} from 'react';
import {changeOwnerEmail, createSalon, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';

type SalonRow = {id: string; values: Record<string, string | number | boolean | null>};

const initial: SalonResult = {ok: false, message: ''};
const input = 'rounded border p-2';
const button = 'rounded bg-[#d9f76e] p-2 font-bold';

/** `[name, label, type]` */
const editFields = [['name', 'Salon name', 'text'], ['city', 'City', 'text'], ['area', 'Area', 'text']] as const;
const emailField = ['owner_email', 'Owner email', 'email'] as const;
const createFields = [editFields[0], ['owner_name', 'Owner name', 'text'], emailField, editFields[1], editFields[2]] as const;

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
        <div className="grid gap-3 lg:grid-cols-2">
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
            <Approval id={row.id} name={value(row, 'name')} approved={status === 'approved'} />
          )}
          {owner === 'invited' && <SalonButton action={resendInvitation.bind(null, row.id)} label="Resend invitation" />}
          <details>
            <summary className="cursor-pointer underline">Edit details</summary>
            <SalonForm title={`Edit ${value(row, 'name')}`} fields={editFields} row={row} action={updateSalon.bind(null, row.id)} submitLabel="Save" />
            {owner === 'invited' && (
              <SalonForm
                title={`Change owner email for ${value(row, 'name')}`}
                description="Changing the address replaces the previous invitation and sends a new one."
                fields={[emailField]}
                row={row}
                action={changeOwnerEmail.bind(null, row.id)}
                submitLabel="Change email"
              />
            )}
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

/**
 * One component for both directions, so the reply stays on screen when the salon changes state. Withdrawing
 * hides the salon from the public, so it takes a second, explicit click.
 */
function Approval({id, name, approved}: {id: string; name: string; approved: boolean}) {
  const [result, submit, pending] = useActionState(setApproval.bind(null, id, !approved), initial);
  const [confirming, setConfirming] = useState(false);
  const withdrawButton = useRef<HTMLButtonElement>(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    if (!confirming && restoreFocus.current) {
      restoreFocus.current = false;
      withdrawButton.current?.focus();
    }
  }, [confirming]);

  const cancel = () => {
    restoreFocus.current = true;
    setConfirming(false);
  };
  // Inside a form action this update is applied together with the reply, so the question stays while waiting.
  const withdraw = () => {
    setConfirming(false);
    submit();
  };
  return (
    <div className="grid justify-items-start gap-1">
      {!approved ? (
        <form action={submit}>
          <button disabled={pending} className={button}>{pending ? 'Working…' : 'Approve'}</button>
        </form>
      ) : confirming ? (
        <form action={withdraw} aria-label={`Confirm withdrawal for ${name}`} className="grid gap-2 rounded-xl border p-3">
          <p>Withdraw approval of {name}? The public will no longer see this salon.</p>
          <div className="flex flex-wrap gap-2">
            <button disabled={pending} className={button}>{pending ? 'Working…' : 'Yes, withdraw'}</button>
            <button type="button" autoFocus disabled={pending} onClick={cancel} className="rounded border p-2">Cancel</button>
          </div>
        </form>
      ) : (
        <button ref={withdrawButton} type="button" disabled={pending} onClick={() => setConfirming(true)} className={button}>Withdraw approval</button>
      )}
      <p role="status">{result.message}</p>
    </div>
  );
}

type FormProps = {
  title: string;
  description?: string;
  fields: readonly (readonly [string, string, string])[];
  action: (previous: SalonResult, form: FormData) => Promise<SalonResult>;
  submitLabel: string;
  row?: SalonRow;
  resetOnSuccess?: boolean;
};

/** The same limits as the server action. */
const maxLength = (name: string) => (name === 'owner_email' ? 254 : name === 'name' || name === 'owner_name' ? 120 : 200);

function SalonForm({title, description, fields, action, submitLabel, row, resetOnSuccess}: FormProps) {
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
      {description && <p className="text-sm">{description}</p>}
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
