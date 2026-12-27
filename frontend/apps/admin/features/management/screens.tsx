import Link from 'next/link';
import {BarChart, StatusBadge, istDate, istDateTime, money, type Column, type RecordRow, type Tone} from '@salon/ui';
import styles from './screens.module.css';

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
  appointments: [
    {key: 'starts_at', label: 'When', render: (r) => istDateTime(str(r, 'starts_at'))},
    {key: 'salon_name', label: 'Salon', render: (r) => str(r, 'salon_name') || '—'},
    {key: 'stylist_name', label: 'Stylist', render: (r) => str(r, 'stylist_name') || '—'},
    {key: 'customer_name', label: 'Customer', render: (r) => str(r, 'customer_name') || '—'},
    {key: 'services', label: 'Services', render: (r) => str(r, 'services') || '—'},
    {key: 'total', label: 'Total', align: 'right', render: (r) => money(num(str(r, 'total')))},
    {key: 'status', label: 'Status', render: (r) => <span className={styles.status} data-status={str(r, 'status')}>{appointmentLabel(str(r, 'status'))}</span>},
  ],
};

const emptyFor: Record<string, {title: string; body?: string}> = {
  audit: {title: 'No activity recorded yet.'},
  reports: {title: 'No bookings in the last 30 days.'},
  appointments: {title: 'No appointments match this view.', body: 'Nothing is booked in the selected range.'},
};

// ── Toolbars (GET forms, so a view is linkable and survives reload; no client code needed) ──
function DateRange({basePath, from, to, children}: {basePath: string; from: string; to: string; children?: React.ReactNode}) {
  return (
    <form action={basePath} className={styles.toolbar}>
      <label className={styles.field}>From<input name="from" type="date" defaultValue={from} /></label>
      <label className={styles.field}>To<input name="to" type="date" defaultValue={to} /></label>
      <button className={styles.apply}>Apply</button>
      {(from || to) && <Link href={basePath} className={styles.clear}>Clear</Link>}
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
    <div className={styles.chips} role="group" aria-label="Filter by status">
      <Link href={href('')} aria-current={status ? undefined : 'true'} className={styles.chip}>All</Link>
      {APPOINTMENT_STATUSES.map((s) => (
        <Link key={s} href={href(s)} aria-current={status === s ? 'true' : undefined} className={styles.chip}>{appointmentLabel(s)}</Link>
      ))}
    </div>
  );
}

function Pagination({basePath, query, nextCursor}: {basePath: string; query: Record<string, string>; nextCursor?: string | null}) {
  if (!nextCursor) return null;
  const params = new URLSearchParams({...query, cursor: nextCursor});
  return <Link className={`${styles.outline} ${styles.next}`} href={`${basePath}?${params.toString()}`}>Next page</Link>;
}

/** Oldest first for the chart, with a short date under every few bars so they do not run together. */
function chartDays(rows: RecordRow[]) {
  const days = [...rows].sort((a, b) => str(a, 'period').localeCompare(str(b, 'period')));
  const every = Math.ceil(days.length / 6);
  return days.map((row, index) => {
    const label = istDate(str(row, 'period'));
    return {label, value: num(str(row, 'bookings')), tick: index % every === 0 ? label.replace(/ \d{4}$/, '') : ''};
  });
}

const allZero = (rows: RecordRow[]) => rows.every((r) => num(str(r, 'revenue')) === 0 && num(str(r, 'bookings')) === 0 && num(str(r, 'new_salons')) === 0);

/**
 * The generic management screens — audit, reports, appointments — on `DataTable` with real labels, IST dates,
 * `money`, status badges and a named empty state. Date range (audit, reports) and a CSV export
 * (reports) are GET forms. All are read-only.
 */
export function Screen({slug, data, basePath, query, exportHref, pager}: {
  slug: string;
  data: ScreenData;
  basePath: string;
  query: Record<string, string>;
  exportHref?: string;
  /** Numbered pages, for a list that knows its total. Others offer "Next page". */
  pager?: React.ReactNode;
}) {
  const columns = columnsFor[slug] ?? [];
  const empty = emptyFor[slug] ?? {title: 'No records found.'};
  const rows = data.rows;
  const showReportsZero = slug === 'reports' && rows.length > 0 && allZero(rows);

  const align = (column: Column) => (column.align === 'right' ? styles.right : undefined);
  const rowsOrEmpty = rows.length === 0
    ? (
      <div className={styles.empty}>
        <h2>{empty.title}</h2>
        {empty.body && <p>{empty.body}</p>}
      </div>
    )
    : (
      <div className={styles.tableCard}>
        <table>
          <caption className="ui-sr-only">{`${slug} list`}</caption>
          <thead><tr>{columns.map((c) => <th key={c.key} scope="col" className={align(c)}>{c.label}</th>)}</tr></thead>
          <tbody>{rows.map((row) => <tr key={row.id}>{columns.map((c) => <td key={c.key} className={align(c)}>{c.render ? c.render(row) : str(row, c.key) || '—'}</td>)}</tr>)}</tbody>
        </table>
      </div>
    );

  return (
    <div className={styles.stack}>
      {(slug === 'audit' || slug === 'reports' || slug === 'appointments') && (
        <DateRange basePath={basePath} from={query.from ?? ''} to={query.to ?? ''}>
          {slug === 'reports' && exportHref && <a href={exportHref} className={`${styles.outline} ${styles.end}`}>Export CSV</a>}
        </DateRange>
      )}
      {slug === 'appointments' && <StatusChips basePath={basePath} status={query.status ?? ''} carry={{...(query.from ? {from: query.from} : {}), ...(query.to ? {to: query.to} : {})}} />}

      {slug === 'reports' && data.metrics && (
        <div className={styles.stats}>
          {data.metrics.map((m) => (
            <div key={m.label} className={styles.stat}>
              <span>{m.label}</span>
              <strong>{m.label.startsWith('Revenue') ? money(num(String(m.value))) : m.value}</strong>
            </div>
          ))}
        </div>
      )}
      {slug === 'reports' && rows.some((r) => num(str(r, 'bookings')) > 0) && (
        <section aria-labelledby="reports-chart" className={styles.panel}>
          <h2 id="reports-chart">Bookings per day</h2>
          <div className="mt-3"><BarChart data={chartDays(rows)} label="Bookings per day over the reported range" /></div>
        </section>
      )}
      {showReportsZero && <p className="ui-muted" role="status">No bookings in the last 30 days.</p>}

      {rowsOrEmpty}
      {pager === undefined ? <Pagination basePath={basePath} query={query} nextCursor={data.next_cursor} /> : pager}
    </div>
  );
}
