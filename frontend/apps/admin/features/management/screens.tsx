import Link from 'next/link';
import {BarChart, ButtonLink, DataTable, EmptyState, Metric, RecordEditor, StatusBadge, istDate, istDateTime, money, type Column, type Field, type RecordRow, type Tone} from '@salon/ui';
import {mutate} from './actions';
import {EditRowDrawer} from './editable';

export type ScreenData = {rows: RecordRow[]; metrics?: {label: string; value: string | number}[]; next_cursor?: string | null};

const str = (row: RecordRow, key: string) => String(row.values[key] ?? '');
const titleCase = (text: string) => text.replaceAll(/[._]/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

// ── Badges ────────────────────────────────────────────────────────────────
// Colour never carries the meaning alone: each badge writes its own word. `info` renders in the ink/sage
// family, not blue — the design system has no blue info token and this task must not edit packages/ui.

const roleLabels: Record<string, {label: string; tone: Tone}> = {
  super_admin: {label: 'Super admin', tone: 'info'},
  tenant_admin: {label: 'Salon owner', tone: 'muted'},
  stylist: {label: 'Stylist', tone: 'muted'},
  customer: {label: 'Customer', tone: 'muted'},
};
const accountTones: Record<string, Tone> = {active: 'ok', suspended: 'bad', disabled: 'bad', invited: 'warn', pending: 'warn', anonymised: 'muted'};
const subscriptionTones: Record<string, Tone> = {active: 'ok', trial: 'info', suspended: 'bad'};
const appointmentTones: Record<string, Tone> = {confirmed: 'info', completed: 'ok', cancelled: 'bad', no_show: 'warn'};
const APPOINTMENT_STATUSES = ['confirmed', 'completed', 'cancelled', 'no_show'] as const;
const appointmentLabel = (status: string) => (status === 'no_show' ? 'No show' : titleCase(status));

export function RoleBadge({role}: {role: string}) {
  const found = roleLabels[role];
  return <StatusBadge label={found?.label ?? titleCase(role)} tone={found?.tone ?? 'muted'} />;
}
export function AccountStatusBadge({status}: {status: string}) {
  return <StatusBadge label={titleCase(status)} tone={accountTones[status] ?? 'muted'} dot />;
}
export function SubscriptionBadge({status}: {status: string}) {
  const label = status === 'trial' ? 'Trial' : titleCase(status);
  return <StatusBadge label={label} tone={subscriptionTones[status] ?? 'muted'} dot />;
}
export function BillingBadge({interval}: {interval: string}) {
  return <StatusBadge label={interval === 'yearly' ? 'Yearly' : 'Monthly'} tone="muted" />;
}

// ── Audit action wording — an explicit map, never a regex (UX plan §3.7). Unknown actions fall back to a
//    readable title-cased form rather than the raw dotted string. ──
const auditActions: Record<string, string> = {
  'tenant.status_changed': 'Salon status changed',
  'tenant.created': 'Salon created',
  'tenant.updated': 'Salon details changed',
  'tenant.invited': 'Owner invited',
  'settings.updated': 'Platform settings changed',
  'category.created': 'Category created',
  'category.updated': 'Category changed',
  'plan.created': 'Plan created',
  'plan.updated': 'Plan changed',
  'subscription.assigned': 'Plan assigned to salon',
};
const auditAction = (action: string) => auditActions[action] ?? titleCase(action);

// ── Column specs per slug ───────────────────────────────────────────────────
const num = (value: string) => Number(value.replace(/[^\d.-]/g, '')) || 0;

const columnsFor: Record<string, Column[]> = {
  users: [
    {key: 'name', label: 'Name'},
    {key: 'email', label: 'Email', render: (r) => <span className="break-all">{str(r, 'email') || '—'}</span>},
    {key: 'role', label: 'Role', render: (r) => <RoleBadge role={str(r, 'role')} />},
    {key: 'status', label: 'Status', render: (r) => <AccountStatusBadge status={str(r, 'status')} />},
    {key: 'created_at', label: 'Joined', render: (r) => istDate(str(r, 'created_at'))},
  ],
  audit: [
    {key: 'created_at', label: 'When', render: (r) => istDateTime(str(r, 'created_at'))},
    {key: 'actor', label: 'Who'},
    {key: 'action', label: 'Action', render: (r) => auditAction(str(r, 'action'))},
    {key: 'target', label: 'Target', render: (r) => <span className="break-all">{str(r, 'target') || '—'}</span>},
    {
      key: 'changes',
      label: 'Changes',
      render: (r) => {
        const changes = str(r, 'changes');
        return changes ? <details><summary className="tap cursor-pointer underline">View</summary><pre className="mt-1 whitespace-pre-wrap break-all text-xs">{changes}</pre></details> : <span>—</span>;
      },
    },
  ],
  reports: [
    {key: 'period', label: 'Date', render: (r) => istDate(str(r, 'period'))},
    {key: 'revenue', label: 'Revenue', align: 'right', render: (r) => money(num(str(r, 'revenue')))},
    {key: 'bookings', label: 'Bookings', align: 'right'},
    {key: 'new_salons', label: 'New salons', align: 'right'},
  ],
  plans: [
    {key: 'name', label: 'Plan'},
    {key: 'price', label: 'Price', align: 'right', render: (r) => money(num(str(r, 'price')))},
    {key: 'billing_interval', label: 'Billing', render: (r) => <BillingBadge interval={str(r, 'billing_interval')} />},
    {key: 'active', label: 'Active', render: (r) => <StatusBadge label={r.values.active === false ? 'Retired' : 'Active'} tone={r.values.active === false ? 'muted' : 'ok'} dot />},
    {key: 'salons', label: 'Salons', align: 'right'},
  ],
  appointments: [
    {key: 'starts_at', label: 'When', render: (r) => istDateTime(str(r, 'starts_at'))},
    {key: 'salon_name', label: 'Salon', render: (r) => str(r, 'salon_name') || '—'},
    {key: 'stylist_name', label: 'Stylist', render: (r) => str(r, 'stylist_name') || '—'},
    {key: 'customer_name', label: 'Customer', render: (r) => str(r, 'customer_name') || '—'},
    {key: 'services', label: 'Services', render: (r) => str(r, 'services') || '—'},
    {key: 'total', label: 'Total', align: 'right', render: (r) => money(num(str(r, 'total')))},
    {key: 'status', label: 'Status', render: (r) => <StatusBadge label={appointmentLabel(str(r, 'status'))} tone={appointmentTones[str(r, 'status')] ?? 'muted'} dot />},
  ],
  stylists: [
    {key: 'name', label: 'Name'},
    {key: 'salon_name', label: 'Salon', render: (r) => str(r, 'salon_name') || '—'},
    {key: 'branch_count', label: 'Branches', align: 'right'},
    {key: 'active', label: 'Active', render: (r) => <StatusBadge label={r.values.active === false ? 'Inactive' : 'Active'} tone={r.values.active === false ? 'muted' : 'ok'} dot />},
    {key: 'created_at', label: 'Joined', render: (r) => istDate(str(r, 'created_at'))},
  ],
};

const emptyFor: Record<string, {title: string; body?: string}> = {
  audit: {title: 'No activity recorded yet.'},
  reports: {title: 'No bookings in the last 30 days.'},
  plans: {title: 'No plans yet.', body: 'Add one before assigning a subscription.'},
  appointments: {title: 'No appointments match this view.', body: 'Nothing is booked in the selected range.'},
  stylists: {title: 'No stylists yet.', body: 'Stylists appear here once salons add them.'},
};

// ── Toolbars (GET forms, so a view is linkable and survives reload; no client code needed) ──
function DateRange({basePath, from, to, children}: {basePath: string; from: string; to: string; children?: React.ReactNode}) {
  return (
    <form action={basePath} className="flex flex-wrap items-end gap-2">
      <label className="grid gap-1 text-sm">From<input name="from" type="date" defaultValue={from} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">To<input name="to" type="date" defaultValue={to} className="ui-chip" /></label>
      <button className="ui-btn ui-btn-primary">Apply</button>
      {(from || to) && <Link href={basePath} className="tap underline">Clear</Link>}
      {children}
    </form>
  );
}

function StatusChips({basePath, status, carry}: {basePath: string; status: string; carry: Record<string, string>}) {
  const href = (next: string) => {
    const params = new URLSearchParams(carry);
    if (next) params.set('status', next);
    const qs = params.toString();
    return qs ? `${basePath}?${qs}` : basePath;
  };
  return (
    <div className="ui-subnav" role="group" aria-label="Filter by status">
      <Link href={href('')} aria-current={status ? undefined : 'true'} className={`ui-chip ${status ? '' : 'ui-chip-active'}`.trimEnd()}>All</Link>
      {APPOINTMENT_STATUSES.map((s) => (
        <Link key={s} href={href(s)} aria-current={status === s ? 'true' : undefined} className={`ui-chip ${status === s ? 'ui-chip-active' : ''}`.trimEnd()}>{appointmentLabel(s)}</Link>
      ))}
    </div>
  );
}

function Pagination({basePath, query, nextCursor}: {basePath: string; query: Record<string, string>; nextCursor?: string | null}) {
  if (!nextCursor) return null;
  const params = new URLSearchParams({...query, cursor: nextCursor});
  return <Link className="tap underline" href={`${basePath}?${params.toString()}`}>Next page</Link>;
}

const allZero = (rows: RecordRow[]) => rows.every((r) => num(str(r, 'revenue')) === 0 && num(str(r, 'bookings')) === 0 && num(str(r, 'new_salons')) === 0);

/**
 * The generic management screens — users, audit, reports, plans — on `DataTable` with real labels, IST dates,
 * `money`, status badges and a named empty state. Search (users), date range (audit, reports) and a CSV export
 * (reports) are GET forms. Plans gains a create form and a per-row edit drawer; the others are read-only today.
 */
export function Screen({role, slug, data, canWrite, basePath, query, fields, exportHref}: {
  role: string;
  slug: string;
  data: ScreenData;
  canWrite: boolean;
  basePath: string;
  query: Record<string, string>;
  fields: readonly Field[];
  exportHref?: string;
}) {
  const columns = columnsFor[slug] ?? [];
  const empty = emptyFor[slug] ?? {title: 'No records found.'};
  const rows = data.rows;
  const showReportsZero = slug === 'reports' && rows.length > 0 && allZero(rows);

  const editFields = [...fields];
  const rowsOrEmpty = rows.length === 0
    ? <EmptyState title={empty.title} body={empty.body} />
    : (
      <DataTable
        columns={canWrite && slug === 'plans' ? [...columns, {key: '_edit', label: 'Edit', render: (r) => <EditRowDrawer title={`Edit ${str(r, 'name')}`} fields={editFields} row={r} action={mutate.bind(null, role, slug, r.id)} />}] : columns}
        rows={rows}
        caption={`${slug} list`}
      />
    );

  return (
    <div className="grid gap-5">
      {(slug === 'audit' || slug === 'reports' || slug === 'appointments') && (
        <DateRange basePath={basePath} from={query.from ?? ''} to={query.to ?? ''}>
          {slug === 'reports' && exportHref && <ButtonLink href={exportHref}>Export CSV</ButtonLink>}
        </DateRange>
      )}
      {slug === 'appointments' && <StatusChips basePath={basePath} status={query.status ?? ''} carry={{...(query.from ? {from: query.from} : {}), ...(query.to ? {to: query.to} : {})}} />}

      {slug === 'reports' && data.metrics && (
        <div className="grid gap-4 md:grid-cols-3">
          {data.metrics.map((m) => <Metric key={m.label} label={m.label} value={m.label.startsWith('Revenue') ? money(num(String(m.value))) : m.value} />)}
        </div>
      )}
      {slug === 'reports' && rows.length > 0 && !showReportsZero && (
        <section aria-labelledby="reports-chart" className="ui-card">
          <h2 id="reports-chart" className="ui-display text-lg font-bold">Bookings per day</h2>
          <div className="mt-3"><BarChart data={rows.map((r) => ({label: istDate(str(r, 'period')), value: num(str(r, 'bookings'))}))} label="Bookings per day over the reported range" /></div>
        </section>
      )}
      {showReportsZero && <p className="ui-muted" role="status">No bookings in the last 30 days.</p>}

      {rowsOrEmpty}
      <Pagination basePath={basePath} query={query} nextCursor={data.next_cursor} />

      {canWrite && slug === 'plans' && (
        <section aria-labelledby="plans-add" className="max-w-xl">
          <h2 id="plans-add" className="ui-display mb-2 text-lg font-bold">Add a plan</h2>
          <RecordEditor fields={editFields} action={mutate.bind(null, role, slug, undefined)} />
        </section>
      )}
    </div>
  );
}
