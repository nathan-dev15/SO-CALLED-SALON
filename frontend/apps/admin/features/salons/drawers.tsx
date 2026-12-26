'use client';
import {startTransition, useActionState, type FormEvent} from 'react';
import {ConfirmAction, Drawer, StatusBadge, type RecordRow, type Tone} from '@salon/ui';
import {changeOwnerEmail, changeStatus, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';
import {STATUS_LABELS} from './query';

type SalonRow = RecordRow;
const initial: SalonResult = {ok: false, message: ''};

/** `[name, label, type, optional]` */
const editFields = [
  ['name', 'Salon name', 'text'], ['address', 'Street / building address', 'text', true], ['area', 'Locality', 'text'], ['city', 'City', 'text'],
  ['state', 'State', 'text', true], ['postal_code', 'PIN code', 'text', true], ['phone', 'Shop phone (public)', 'tel', true],
] as const;
const emailField = ['owner_email', 'Owner email', 'email'] as const;

const value = (row: SalonRow, key: string) => String(row.values[key] ?? '');
const approvalTones: Record<string, Tone> = {approved: 'ok', pending: 'warn', suspended: 'bad', rejected: 'bad', closed: 'muted'};
const ownerLabels: Record<string, string> = {invited: 'Invited, not yet accepted', active: 'Active'};

type DrawerProps = {row: SalonRow; open: boolean; onClose: () => void};

/** Approval on its own: approve or reject a new salon, suspend or reactivate a listed one. */
export function VerificationDrawer({row, open, onClose}: DrawerProps) {
  const status = value(row, 'status');
  const name = value(row, 'name');
  return (
      <Drawer open={open} title={`Verification: ${name}`} onClose={onClose}>
        <p className="mb-3"><StatusBadge label={STATUS_LABELS[status] ?? status} tone={approvalTones[status] ?? 'muted'} dot /></p>
        {['pending', 'approved', 'suspended'].includes(status)
          ? <StatusActions id={row.id} name={name} status={status} />
          : <p className="ui-muted">There is nothing to decide for this salon.</p>}
      </Drawer>
  );
}

export function ManageDrawer({row, open, onClose}: DrawerProps) {
  const status = value(row, 'status');
  const owner = value(row, 'owner_status');
  const name = value(row, 'name');
  return (
      <Drawer open={open} title={name} onClose={onClose}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <dt className="ui-muted">Place</dt><dd>{[value(row, 'area'), value(row, 'city')].filter(Boolean).join(', ') || '—'}</dd>
          <dt className="ui-muted">Owner</dt><dd className="break-all">{value(row, 'owner_name')} ({value(row, 'owner_email')})</dd>
          <dt className="ui-muted">Salon</dt><dd><StatusBadge label={STATUS_LABELS[status] ?? status} tone={approvalTones[status] ?? 'muted'} dot /></dd>
          <dt className="ui-muted">Owner account</dt><dd><StatusBadge label={ownerLabels[owner] ?? owner} tone={owner === 'active' ? 'ok' : 'warn'} /></dd>
        </dl>
        <StatusActions id={row.id} name={name} status={status} />
        {owner === 'invited' && <SalonButton action={resendInvitation.bind(null, row.id)} label="Resend invitation" />}
        <SalonForm title={`Edit ${name}`} fields={editFields} row={row} action={updateSalon.bind(null, row.id)} submitLabel="Save" />
        {owner === 'invited' && (
          <SalonForm title={`Change owner email for ${name}`} description="Changing the address replaces the previous invitation and sends a new one." fields={[emailField]} row={row} action={changeOwnerEmail.bind(null, row.id)} submitLabel="Change email" />
        )}
      </Drawer>
  );
}

function SalonButton({action, label}: {action: (previous: SalonResult) => Promise<SalonResult>; label: string}) {
  const [result, submit, pending] = useActionState(action, initial);
  return (
    <form action={submit} className="grid justify-items-start gap-1">
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Working…' : label}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

/** The five status moves. Approve and Reactivate are a single click; Reject, Suspend and Withdraw approval are
    destructive (they hide the salon) and go through ConfirmAction, which asks and restores focus on cancel. */
function StatusActions({id, name, status}: {id: string; name: string; status: string}) {
  return (
    <div className="grid justify-items-start gap-2">
      {status === 'pending' && (
        <>
          <SalonButton action={changeStatus.bind(null, id, 'active')} label="Approve" />
          <ConfirmAction label="Reject" question={`Reject ${name}? The owner will not be able to use it.`} confirmLabel="Yes, reject" formLabel={`Confirm reject ${name}`} action={changeStatus.bind(null, id, 'rejected')} />
        </>
      )}
      {status === 'approved' && (
        <>
          <ConfirmAction label="Suspend" question={`Suspend ${name}? It disappears from the public listing.`} confirmLabel="Yes, suspend" formLabel={`Confirm suspend ${name}`} action={changeStatus.bind(null, id, 'suspended')} />
          <ConfirmAction label="Withdraw approval" question={`Withdraw approval for ${name}? The public will no longer see this salon.`} confirmLabel="Yes, withdraw" formLabel={`Confirm withdraw approval for ${name}`} action={(previous) => setApproval(id, false, previous)} />
        </>
      )}
      {status === 'suspended' && <SalonButton action={changeStatus.bind(null, id, 'active')} label="Reactivate" />}
    </div>
  );
}

type FormProps = {
  title: string;
  description?: string;
  fields: readonly (readonly [string, string, string, boolean?])[];
  action: (previous: SalonResult, form: FormData) => Promise<SalonResult>;
  submitLabel: string;
  row?: SalonRow;
};

/** The same limits as the server action. */
const limits: Record<string, number> = {owner_email: 254, name: 120, owner_name: 120, city: 200, area: 200, postal_code: 6, phone: 30};
const maxLength = (name: string) => limits[name] ?? 500;

function SalonForm({title, description, fields, action, submitLabel, row}: FormProps) {
  const [result, submit, pending] = useActionState(action, initial);
  // React resets a form after its `action` runs, even when the save failed. Submitting from onSubmit avoids
  // that, so the typed values are kept; `action` stays so the form still posts before hydration.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return (
    <form action={submit} onSubmit={save} aria-label={title} className="mt-2 grid gap-2 rounded-xl border border-[color:var(--line)] p-4">
      <h3 className="ui-display font-bold">{title}</h3>
      {description && <p className="text-sm">{description}</p>}
      {fields.map(([name, label, type, optional]) => (
        <label key={name} className="grid gap-1 text-sm">
          {label}
          <input name={name} type={type} required={!optional} maxLength={maxLength(name)} defaultValue={row ? value(row, name) : ''} className="ui-chip" />
        </label>
      ))}
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : submitLabel}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
