'use client';
import Link from 'next/link';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent} from 'react';
import {ConfirmAction, DataTable, Drawer, EmptyState, StatusBadge, type ActionResult, type Column, type RecordRow, type Tone} from '@salon/ui';
import {changeOwnerEmail, changeStatus, createSalon, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';

type SalonRow = RecordRow;
const initial: SalonResult = {ok: false, message: ''};

/** `[name, label, type]` */
const editFields = [['name', 'Salon name', 'text'], ['city', 'City', 'text'], ['area', 'Area', 'text']] as const;
const emailField = ['owner_email', 'Owner email', 'email'] as const;
const createFields = [editFields[0], ['owner_name', 'Owner name', 'text'], emailField, editFields[1], editFields[2]] as const;

const value = (row: SalonRow, key: string) => String(row.values[key] ?? '');
const approvalLabels: Record<string, string> = {approved: 'Approved', pending: 'Waiting for approval', suspended: 'Suspended', rejected: 'Rejected', closed: 'Closed'};
const approvalTones: Record<string, Tone> = {approved: 'ok', pending: 'warn', suspended: 'bad', rejected: 'bad', closed: 'muted'};
const ownerLabels: Record<string, string> = {invited: 'Invited, not yet accepted', active: 'Active'};

const STATUSES = ['all', 'pending', 'approved', 'suspended', 'rejected', 'closed'] as const;
export const SALON_BASE = '/dashboard/tenants';

/**
 * The salon lifecycle, re-skinned onto `DataTable` with status badges, a `?search=` box and a status filter —
 * the detail and all eight actions move into a right-hand `Drawer` so a row can still carry approve / reject /
 * suspend / reactivate / withdraw / resend-invitation / edit / change-owner-email. Destructive moves (reject,
 * suspend, withdraw) go through the shared `ConfirmAction`; the rest are a single click.
 */
export function Salons({rows, canWrite, search = '', status = 'all'}: {rows: SalonRow[]; canWrite: boolean; search?: string; status?: string}) {
  const columns: Column[] = [
    {key: 'name', label: 'Salon'},
    {key: 'place', label: 'Place', render: (r) => [value(r, 'area'), value(r, 'city')].filter(Boolean).join(', ') || '—'},
    {key: 'owner_email', label: 'Owner', render: (r) => <span className="break-all">{value(r, 'owner_email') || '—'}</span>},
    {key: 'status', label: 'Status', render: (r) => <StatusBadge label={approvalLabels[value(r, 'status')] ?? value(r, 'status')} tone={approvalTones[value(r, 'status')] ?? 'muted'} dot />},
    {key: 'owner_status', label: 'Owner account', render: (r) => <StatusBadge label={ownerLabels[value(r, 'owner_status')] ?? value(r, 'owner_status')} tone={value(r, 'owner_status') === 'active' ? 'ok' : 'warn'} />},
  ];
  if (canWrite) columns.push({key: '_manage', label: 'Manage', render: (r) => <Manage row={r} />});

  return (
    <div className="grid gap-5">
      <Toolbar search={search} status={status} />
      {canWrite && <SalonForm title="Add salon" fields={createFields} action={createSalon} submitLabel="Create salon" resetOnSuccess />}
      {rows.length === 0
        ? <EmptyState title={status === 'all' && !search ? 'No salons yet.' : 'No salons match this view.'} body={status === 'all' && !search ? 'Create the first one to invite its owner.' : undefined} action={status === 'all' && !search ? undefined : <Link href={SALON_BASE} className="tap underline">Clear filters</Link>} />
        : <DataTable columns={columns} rows={rows} caption="salons list" />}
    </div>
  );
}

function Toolbar({search, status}: {search: string; status: string}) {
  const href = (next: string) => (next === 'all' ? SALON_BASE : `${SALON_BASE}?status=${next}`) + (search ? `${next === 'all' ? '?' : '&'}search=${encodeURIComponent(search)}` : '');
  return (
    <div className="grid gap-3">
      <div className="ui-subnav" role="group" aria-label="Filter by status">
        {STATUSES.map((s) => (
          <Link key={s} href={href(s)} aria-current={status === s ? 'true' : undefined} className={`ui-chip ${status === s ? 'ui-chip-active' : ''}`.trimEnd()}>
            {s === 'all' ? 'All' : (approvalLabels[s] ?? s)}
          </Link>
        ))}
      </div>
      <form action={SALON_BASE} className="flex flex-wrap items-end gap-2" role="search">
        {status !== 'all' && <input type="hidden" name="status" value={status} readOnly />}
        <label className="grid gap-1 text-sm">Search
          <input name="search" type="search" defaultValue={search} placeholder="Salon name or owner email" maxLength={80} className="ui-chip" />
        </label>
        <button className="ui-btn ui-btn-primary">Search</button>
        {search && <Link href={status === 'all' ? SALON_BASE : `${SALON_BASE}?status=${status}`} className="tap underline">Clear</Link>}
      </form>
    </div>
  );
}

function Manage({row}: {row: SalonRow}) {
  const [open, setOpen] = useState(false);
  const status = value(row, 'status');
  const owner = value(row, 'owner_status');
  const name = value(row, 'name');
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => setOpen(true)}>Manage</button>
      <Drawer open={open} title={name} onClose={() => setOpen(false)}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <dt className="ui-muted">Place</dt><dd>{[value(row, 'area'), value(row, 'city')].filter(Boolean).join(', ') || '—'}</dd>
          <dt className="ui-muted">Owner</dt><dd className="break-all">{value(row, 'owner_name')} ({value(row, 'owner_email')})</dd>
          <dt className="ui-muted">Salon</dt><dd><StatusBadge label={approvalLabels[status] ?? status} tone={approvalTones[status] ?? 'muted'} dot /></dd>
          <dt className="ui-muted">Owner account</dt><dd><StatusBadge label={ownerLabels[owner] ?? owner} tone={owner === 'active' ? 'ok' : 'warn'} /></dd>
        </dl>
        <StatusActions id={row.id} name={name} status={status} />
        {owner === 'invited' && <SalonButton action={resendInvitation.bind(null, row.id)} label="Resend invitation" />}
        <SalonForm title={`Edit ${name}`} fields={editFields} row={row} action={updateSalon.bind(null, row.id)} submitLabel="Save" />
        {owner === 'invited' && (
          <SalonForm title={`Change owner email for ${name}`} description="Changing the address replaces the previous invitation and sends a new one." fields={[emailField]} row={row} action={changeOwnerEmail.bind(null, row.id)} submitLabel="Change email" />
        )}
      </Drawer>
    </>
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
    <form ref={form} action={submit} onSubmit={save} aria-label={title} className="mt-2 grid gap-2 rounded-xl border border-[color:var(--line)] p-4">
      <h3 className="ui-display font-bold">{title}</h3>
      {description && <p className="text-sm">{description}</p>}
      {fields.map(([name, label, type]) => (
        <label key={name} className="grid gap-1 text-sm">
          {label}
          <input name={name} type={type} required maxLength={maxLength(name)} defaultValue={row ? value(row, name) : ''} className="ui-chip" />
        </label>
      ))}
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : submitLabel}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
