'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {ConfirmAction, Drawer, StatusBadge, type RecordRow, type Tone} from '@salon/ui';
import {AccessCard} from './access-card';
import {changeOwnerEmail, changeStatus, newTemporaryPassword, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';
import {STATUS_LABELS} from './query';
import styles from './drawers.module.css';
import {PHONE_PREFIX} from './phone';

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
const ownerLabels: Record<string, string> = {invited: 'Invited, not yet accepted', temporary: 'Temporary password, not yet changed', active: 'Active'};
export type CategoryOption = {id: string; label: string};

type DrawerProps = {row: SalonRow; open: boolean; onClose: () => void};

const SHEET = `ui-modal ${styles.sheet}`;

/** Who this salon is, at the top of both pop-ups. */
function Summary({row}: {row: SalonRow}) {
  const status = value(row, 'status');
  const owner = value(row, 'owner_status');
  return (
    <div className={styles.summary}>
      <span className={styles.avatar} aria-hidden="true">{value(row, 'name').slice(0, 1).toUpperCase()}</span>
      <div className={styles.who}>
        <strong>{value(row, 'owner_name')}</strong>
        <span>{value(row, 'owner_email')}</span>
        <span>{[value(row, 'area'), value(row, 'city')].filter(Boolean).join(', ') || 'No address yet'}</span>
      </div>
      <dl className={styles.badges}>
        <dt>Salon</dt><dd><StatusBadge label={STATUS_LABELS[status] ?? status} tone={approvalTones[status] ?? 'muted'} dot /></dd>
        {owner && <><dt>Owner account</dt><dd><StatusBadge label={ownerLabels[owner] ?? owner} tone={owner === 'active' ? 'ok' : 'warn'} /></dd></>}
      </dl>
    </div>
  );
}

/** What each status means for the salon, so the decision is made knowing it. */
const EXPLAIN: Record<string, string> = {
  pending: 'This salon is waiting for your decision. Approving lists it publicly. Rejecting stops the owner from using it.',
  approved: 'This salon is listed publicly. Suspending or withdrawing approval hides it.',
  suspended: 'This salon is hidden from the public. Reactivating lists it again.',
};

/** Approval on its own: approve or reject a new salon, suspend or reactivate a listed one. */
export function VerificationDrawer({row, open, onClose}: DrawerProps) {
  const status = value(row, 'status');
  const name = value(row, 'name');
  return (
    <Drawer className={SHEET} open={open} title={`Verification: ${name}`} onClose={onClose}>
      <Summary row={row} />
      {EXPLAIN[status]
        ? <><p className={styles.note}>{EXPLAIN[status]}</p><StatusActions id={row.id} name={name} status={status} /></>
        : <p className={styles.note}>There is nothing to decide for this salon.</p>}
    </Drawer>
  );
}

export function ManageDrawer({row, open, onClose, categories = []}: DrawerProps & {categories?: CategoryOption[]}) {
  return (
    <Drawer className={SHEET} open={open} title={value(row, 'name')} onClose={onClose}>
      <ManageTabs row={row} categories={categories} />
    </Drawer>
  );
}

/** Drawn only while the pop-up is open, so it opens on Overview each time. */
function ManageTabs({row, categories}: {row: SalonRow; categories: CategoryOption[]}) {
  const status = value(row, 'status');
  const owner = value(row, 'owner_status');
  const name = value(row, 'name');
  const [tab, setTab] = useState('overview');
  const tabs = [['overview', 'Overview'], ['details', 'Edit details'], ...(owner === 'invited' ? [['owner', 'Owner email']] : [])] as string[][];
  // Every panel stays in the page, so switching tabs keeps what was typed.
  const panel = (key: string) => ({role: 'tabpanel', id: `${row.id}-${key}`, 'aria-labelledby': `${row.id}-${key}-tab`, hidden: tab !== key, className: styles.panel});
  return (
    <>
      <Summary row={row} />
      <div role="tablist" aria-label={`Manage ${name}`} className={styles.tabs}>
        {tabs.map(([key, label]) => (
          <button key={key} type="button" role="tab" id={`${row.id}-${key}-tab`} aria-controls={`${row.id}-${key}`} aria-selected={tab === key} onClick={() => setTab(key!)}>{label}</button>
        ))}
      </div>
      <div {...panel('overview')}>
        <p className={styles.note}>{EXPLAIN[status] ?? 'There is nothing to decide for this salon.'}</p>
        <StatusActions id={row.id} name={name} status={status} />
        {owner === 'invited' && <SalonButton action={resendInvitation.bind(null, row.id)} label="Resend invitation" />}
        {owner === 'temporary' && <SalonButton action={newTemporaryPassword.bind(null, row.id, value(row, 'owner_email'))} label="New temporary password" />}
      </div>
      <div {...panel('details')}>
        <SalonForm title={`Edit ${name}`} fields={editFields} row={row} action={updateSalon.bind(null, row.id)} submitLabel="Save" categories={categories} />
      </div>
      {owner === 'invited' && (
        <div {...panel('owner')}>
          <SalonForm title={`Change owner email for ${name}`} description="Changing the address replaces the previous invitation and sends a new one." fields={[emailField]} row={row} action={changeOwnerEmail.bind(null, row.id)} submitLabel="Change email" />
        </div>
      )}
    </>
  );
}

function SalonButton({action, label}: {action: (previous: SalonResult) => Promise<SalonResult>; label: string}) {
  const [result, submit, pending] = useActionState(action, initial);
  return (
    <form action={submit} className="grid justify-items-start gap-1">
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Working…' : label}</button>
      <p role="status">{result.message}</p>
      {result.access && <AccessCard access={result.access} />}
    </form>
  );
}

/** The five status moves. Approve and Reactivate are a single click; Reject, Suspend and Withdraw approval are
    destructive (they hide the salon) and go through ConfirmAction, which asks and restores focus on cancel. */
function StatusActions({id, name, status}: {id: string; name: string; status: string}) {
  return (
    <div className={styles.actions}>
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
  categories?: CategoryOption[];
};

/** Fields that take the full width of the form. */
const WIDE = new Set(['name', 'address', 'owner_email']);

/** The same limits as the server action. */
const limits: Record<string, number> = {owner_email: 254, name: 120, owner_name: 120, city: 200, area: 200, postal_code: 6, phone: 30};
const maxLength = (name: string) => limits[name] ?? 500;

function SalonForm({title, description, fields, action, submitLabel, row, categories}: FormProps) {
  const [result, submit, pending] = useActionState(action, initial);
  // React resets a form after its `action` runs, even when the save failed. Submitting from onSubmit avoids
  // that, so the typed values are kept; `action` stays so the form still posts before hydration.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return (
    <form action={submit} onSubmit={save} aria-label={title} className={styles.form}>
      {description && <p className={styles.note}>{description}</p>}
      {categories && (
        <label className={styles.wide}>
          Category
          <select name="category_id" defaultValue={row ? value(row, 'category_id') : ''} className="ui-chip">
            <option value="">Not chosen</option>
            {/* A category since set inactive stays selectable for the tenant that has it. */}
            {row && value(row, 'category_id') && !categories.some((c) => c.id === value(row, 'category_id')) && <option value={value(row, 'category_id')}>{value(row, 'category')}</option>}
            {categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
        </label>
      )}
      {fields.map(([name, label, type, optional]) => (
        <label key={name} className={WIDE.has(name) ? styles.wide : undefined}>
          {label}
          <input name={name} type={type} required={!optional} maxLength={maxLength(name)} defaultValue={(row ? value(row, name) : '') || (name === 'phone' ? PHONE_PREFIX : '')} className="ui-chip" />
        </label>
      ))}
      <div className={styles.footer}>
        <p role="status">{result.message}</p>
        <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : submitLabel}</button>
      </div>
    </form>
  );
}
