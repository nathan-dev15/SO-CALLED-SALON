'use client';
import Link from 'next/link';
import {startTransition, useActionState, useEffect, useRef, useState, type ChangeEvent, type FormEvent} from 'react';
import {ConfirmAction, DataTable, Drawer, EmptyState, StatusBadge, type ActionResult, type Column, type RecordRow, type Tone} from '@salon/ui';
import {changeOwnerEmail, changeStatus, resendInvitation, setApproval, updateSalon, type SalonResult} from './actions';

type SalonRow = RecordRow;
const initial: SalonResult = {ok: false, message: ''};

/** `[name, label, type, optional]` */
const editFields = [
  ['name', 'Salon name', 'text'], ['address', 'Street / building address', 'text', true], ['area', 'Locality', 'text'], ['city', 'City', 'text'],
  ['state', 'State', 'text', true], ['postal_code', 'PIN code', 'text', true], ['phone', 'Shop phone (public)', 'tel', true],
] as const;
const emailField = ['owner_email', 'Owner email', 'email'] as const;

const value = (row: SalonRow, key: string) => String(row.values[key] ?? '');
const approvalLabels: Record<string, string> = {approved: 'Active', pending: 'Pending', suspended: 'Suspended', rejected: 'Rejected', closed: 'Closed'};
const approvalTones: Record<string, Tone> = {approved: 'ok', pending: 'warn', suspended: 'bad', rejected: 'bad', closed: 'muted'};
const ownerLabels: Record<string, string> = {invited: 'Invited, not yet accepted', active: 'Active'};

const STATUSES = ['all', 'pending', 'approved', 'suspended', 'rejected', 'closed'] as const;
export const SALON_BASE = '/dashboard/tenants';
export const NEW_SALON = '/dashboard/tenants/new';

const PER_PAGE = [10, 25, 50];
/** The first part of the salon's real id, short enough to read out. */
const shortId = (id: string) => id.slice(0, 8).toUpperCase();

type Sort = {key: string; direction: 'ascending' | 'descending'};

type Props = {rows: SalonRow[]; canWrite: boolean; total?: number; search?: string; status?: string; perPage?: number; offset?: number; previousHref?: string; nextHref?: string};

/**
 * Manage tenants: a filter bar, the table and paging. Every state change stays in the row's Drawer, and
 * destructive ones (reject, suspend, withdraw) go through `ConfirmAction`.
 */
export function Salons({rows, canWrite, total, search = '', status = 'all', perPage = 10, offset = 0, previousHref, nextHref}: Props) {
  const columns: Column[] = [
    {key: 'id', label: 'Tenant ID', render: (r) => <span className="font-mono">{shortId(r.id)}</span>},
    {key: 'name', label: 'Shop / address', render: (r) => <><span className="block font-bold">{value(r, 'name')}</span><span className="ui-muted block">{[value(r, 'area'), value(r, 'city')].filter(Boolean).join(', ') || '—'} · {value(r, 'postal_code') ? `PIN ${value(r, 'postal_code')}` : 'PIN pending'}</span></>},
    {key: 'owner_email', label: 'Owner email', render: (r) => <><span className="block break-all">{value(r, 'owner_email') || '—'}</span>{value(r, 'owner_status') === 'invited' && <span className="ui-muted block">{ownerLabels.invited}</span>}</>},
    {key: 'plan', label: 'Plan', render: (r) => value(r, 'plan') || '—'},
    {key: 'status', label: 'Status', render: (r) => <StatusBadge label={approvalLabels[value(r, 'status')] ?? value(r, 'status')} tone={approvalTones[value(r, 'status')] ?? 'muted'} />},
  ];
  // Orders the rows on this page; the list itself arrives newest first.
  const [sort, setSort] = useState<Sort | null>(null);
  for (const column of columns) {
    const direction = sort?.key === column.key ? sort.direction : undefined;
    column.sort = direction;
    column.header = (
      <button type="button" className="inline-flex min-h-11 items-center gap-1 font-bold uppercase" onClick={() => setSort({key: column.key, direction: direction === 'ascending' ? 'descending' : 'ascending'})}>
        {column.label}<span aria-hidden="true">{direction === 'ascending' ? '↑' : direction === 'descending' ? '↓' : '↕'}</span>
      </button>
    );
  }
  columns.push({key: '_actions', label: 'Actions', render: (r) => <RowActions row={r} canWrite={canWrite} />});
  const sorted = sort
    ? [...rows].sort((a, b) => (sort.direction === 'ascending' ? 1 : -1) * sortValue(a, sort.key).localeCompare(sortValue(b, sort.key)))
    : rows;
  const unfiltered = status === 'all' && !search;
  const pages = total === undefined ? undefined : Math.max(1, Math.ceil(total / perPage));

  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="ui-eyebrow ui-muted">SO-CALLED / Platform</p>
          <h1 className="ui-display text-5xl font-extrabold tracking-tight max-md:text-3xl">Manage tenants</h1>
          <p className="mt-2 text-base text-[color:var(--muted)]">Shop address, owner access, subscriptions and salon activity.</p>
        </div>
        {canWrite && <Link className="ui-btn ui-btn-primary" href={NEW_SALON}><span aria-hidden="true">+</span>Add tenant</Link>}
      </div>
      <FilterPanel applied={[search, status !== 'all'].filter(Boolean).length}>
        <Toolbar search={search} status={status} perPage={perPage} />
      </FilterPanel>
      {rows.length === 0
        ? <EmptyState title={unfiltered ? 'No salons yet.' : 'No salons match this view.'} body={unfiltered ? 'Create the first one to invite its owner.' : undefined} />
        : <DataTable columns={columns} rows={sorted} caption="salons list" />}
      {rows.length > 0 && (
        <nav aria-label="Pages" className="flex flex-wrap items-center justify-between gap-3">
          <p className="ui-muted">Showing {offset + 1}–{offset + rows.length}{total === undefined ? '' : ` of ${total} records`}</p>
          <div className="flex items-center gap-3">
            <PageLink href={previousHref}><span aria-hidden="true">← </span>Previous</PageLink>
            {pages !== undefined && <span className="ui-muted">Page {Math.floor(offset / perPage) + 1} of {pages}</span>}
            <PageLink href={nextHref}>Next<span aria-hidden="true"> →</span></PageLink>
          </div>
        </nav>
      )}
    </div>
  );
}

const sortValue = (row: SalonRow, key: string) => (key === 'id' ? row.id : value(row, key)).toLowerCase();

/** Both directions stay on screen; the one with nowhere to go is a disabled button. */
function PageLink({href, children}: {href?: string; children: React.ReactNode}) {
  return href
    ? <Link className="ui-btn ui-btn-outline" href={href}>{children}</Link>
    : <button type="button" className="ui-btn ui-btn-outline opacity-50" disabled>{children}</button>;
}

function RowActions({row, canWrite}: {row: SalonRow; canWrite: boolean}) {
  const id = encodeURIComponent(row.id);
  return (
    <div className="flex flex-wrap gap-2">
      {canWrite && <Manage row={row} />}
      <Link className="ui-btn ui-btn-outline" href={`/dashboard/appointments?salon=${id}`}>Bookings</Link>
      {canWrite && <Verification row={row} />}
      <Link className="ui-btn ui-btn-outline" href={`/dashboard/audit?salon=${id}`}>Activity</Link>
    </div>
  );
}

/** Approval on its own: approve or reject a new salon, suspend or reactivate a listed one. */
function Verification({row}: {row: SalonRow}) {
  const [open, setOpen] = useState(false);
  const status = value(row, 'status');
  const name = value(row, 'name');
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => setOpen(true)}>Verification</button>
      <Drawer open={open} title={`Verification: ${name}`} onClose={() => setOpen(false)}>
        <p className="mb-3"><StatusBadge label={approvalLabels[status] ?? status} tone={approvalTones[status] ?? 'muted'} dot /></p>
        {['pending', 'approved', 'suspended'].includes(status)
          ? <StatusActions id={row.id} name={name} status={status} />
          : <p className="ui-muted">There is nothing to decide for this salon.</p>}
      </Drawer>
    </>
  );
}

/** Where the folded choice is kept: applying a filter opens a new address, and the panel must stay as it was. */
const FILTERS_KEY = 'admin-tenant-filters-closed';

/** The filters, foldable. Folded, it still says how many are in force, so a short list is not taken for all of it. */
function FilterPanel({applied, children}: {applied: number; children: React.ReactNode}) {
  const [open, setOpen] = useState(true);
  useEffect(() => setOpen(window.localStorage.getItem(FILTERS_KEY) !== '1'), []);
  const toggle = () => {
    window.localStorage.setItem(FILTERS_KEY, open ? '1' : '0');
    setOpen(!open);
  };
  return (
    <div className="ui-table-wrap">
      <button type="button" className="flex min-h-11 w-full items-center justify-between gap-3 px-4 py-2 text-sm font-bold" aria-expanded={open} aria-controls="tenant-filters" onClick={toggle}>
        <span>Filters{applied > 0 && <span className="ui-muted ml-2">{applied} applied</span>}</span>
        <span aria-hidden="true">{open ? '▲' : '▼'}</span>
      </button>
      <div id="tenant-filters" hidden={!open}>{children}</div>
    </div>
  );
}

/** A plain GET form, so a filtered view has its own address. Choosing from a list applies it at once. */
function Toolbar({search, status, perPage}: {search: string; status: string; perPage: number}) {
  const apply = (event: ChangeEvent<HTMLSelectElement>) => event.currentTarget.form?.requestSubmit();
  const key = `${search}|${status}|${perPage}`;
  return <FilterForm key={key} apply={apply} search={search} status={status} perPage={perPage} />;
}

function FilterForm({apply, search, status, perPage}: {apply: (event: ChangeEvent<HTMLSelectElement>) => void; search: string; status: string; perPage: number}) {
  const box = useRef<HTMLInputElement>(null);
  const [typed, setTyped] = useState(search !== '');
  // Empties the box; an applied search is also taken off the list.
  const clearSearch = () => {
    const input = box.current!;
    input.value = '';
    setTyped(false);
    if (search) input.form!.requestSubmit();
    else input.focus();
  };
  return (
    <form action={SALON_BASE} role="search" className="flex flex-wrap items-end gap-3 border-t border-[color:var(--line)] p-4">
      {/* The button sits beside the label, not inside it, so the box is still named "Search". */}
      <div className="relative min-w-52 flex-[2]">
        <label className="grid gap-1 text-sm font-bold">Search
          <input ref={box} name="search" type="search" defaultValue={search} onChange={(e) => setTyped(e.target.value !== '')} placeholder="Salon name or owner email" maxLength={80}
            className="ui-chip w-full pr-12 [&::-webkit-search-cancel-button]:appearance-none" />
        </label>
        {typed && <button type="button" className="absolute bottom-0 right-0 grid h-11 w-11 place-items-center text-xl" aria-label="Clear search" onClick={clearSearch}>×</button>}
      </div>
      <label className="grid min-w-40 flex-1 gap-1 text-sm font-bold">Status
        <select name="status" defaultValue={status} onChange={apply} className="ui-chip w-full">
          {STATUSES.map((s) => <option key={s} value={s}>{s === 'all' ? 'All' : (approvalLabels[s] ?? s)}</option>)}
        </select>
      </label>
      <label className="grid min-w-24 flex-1 gap-1 text-sm font-bold">Rows
        <select name="rows" defaultValue={String(perPage)} onChange={apply} className="ui-chip w-full">
          {PER_PAGE.map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>
      <button className="ui-sr-only">Apply filters</button>
      <Link href={SALON_BASE} className="ui-btn ui-btn-outline">Reset</Link>
    </form>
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
