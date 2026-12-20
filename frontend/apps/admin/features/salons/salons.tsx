'use client';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent} from 'react';
import {changeOwnerEmail, changeStatus, createSalon, resendInvitation, setApproval, updateSalon, type SalonResult, type SalonStatus} from './actions';

type SalonRow = {id: string; values: Record<string, string | number | boolean | null>};

const initial: SalonResult = {ok: false, message: ''};
const input = 'rounded border p-2';
const button = 'rounded bg-[#d9f76e] p-2 font-bold';

/** `[name, label, type]` */
const editFields = [['name', 'Salon name', 'text'], ['city', 'City', 'text'], ['area', 'Area', 'text']] as const;
const emailField = ['owner_email', 'Owner email', 'email'] as const;
const createFields = [editFields[0], ['owner_name', 'Owner name', 'text'], emailField, editFields[1], editFields[2]] as const;

const value = (row: SalonRow, key: string) => String(row.values[key] ?? '');
const approvalLabels: Record<string, string> = {approved: 'Approved', pending: 'Waiting for approval', suspended: 'Suspended', rejected: 'Rejected'};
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
          <StatusActions id={row.id} name={value(row, 'name')} status={status} />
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

type Intent = SalonStatus | 'withdraw';
const buttonLabels: Record<Intent, string> = {active: 'Approve', rejected: 'Reject', suspended: 'Suspend', withdraw: 'Withdraw approval'};
const questions: Partial<Record<Intent, string>> = {
  rejected: 'The owner will not be able to use it.',
  suspended: 'It disappears from the public listing.',
  withdraw: 'The public will no longer see this salon.',
};

/**
 * Every status change of one salon (PATCH /admin/tenants/{id}/status; withdrawing approval still uses the
 * tenant PATCH), in one component so the reply stays on screen when the salon changes state. Moves that hide
 * the salon take a second, explicit click.
 */
function StatusActions({id, name, status}: {id: string; name: string; status: string}) {
  const [result, submit, pending] = useActionState(
    (previous: SalonResult, intent: Intent) => (intent === 'withdraw' ? setApproval(id, false, previous) : changeStatus(id, intent, previous)),
    initial,
  );
  const [confirming, setConfirming] = useState<Intent | null>(null);
  const openers = useRef<Partial<Record<Intent, HTMLButtonElement | null>>>({});
  const opened = useRef<Intent | null>(null);
  const restoreFocus = useRef(false);
  useEffect(() => {
    if (confirming === null && restoreFocus.current) {
      restoreFocus.current = false;
      if (opened.current) openers.current[opened.current]?.focus();
    }
  }, [confirming]);

  const run = (intent: Intent) => {
    setConfirming(null);
    startTransition(() => submit(intent));
  };
  const choices: Intent[] =
    status === 'pending' ? ['active', 'rejected'] : status === 'approved' ? ['suspended', 'withdraw'] : status === 'suspended' ? ['active'] : [];
  const label = (intent: Intent) => (status === 'suspended' && intent === 'active' ? 'Reactivate' : buttonLabels[intent]);
  return (
    <div className="grid justify-items-start gap-1">
      {confirming ? (
        <form action={() => run(confirming)} aria-label={`Confirm ${label(confirming).toLowerCase()} for ${name}`} className="grid gap-2 rounded-xl border p-3">
          <p>{label(confirming)} {name}? {questions[confirming]}</p>
          <div className="flex flex-wrap gap-2">
            <button disabled={pending} className={button}>{pending ? 'Working…' : `Yes, ${confirming === 'withdraw' ? 'withdraw' : label(confirming).toLowerCase()}`}</button>
            <button type="button" autoFocus disabled={pending} onClick={() => { restoreFocus.current = true; setConfirming(null); }} className="rounded border p-2">Cancel</button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          {choices.map((intent) => (
            <button
              key={intent}
              ref={(element) => { openers.current[intent] = element; }}
              type="button"
              disabled={pending}
              onClick={() => { if (questions[intent]) { opened.current = intent; setConfirming(intent); } else run(intent); }}
              className={button}
            >
              {pending ? 'Working…' : label(intent)}
            </button>
          ))}
        </div>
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
