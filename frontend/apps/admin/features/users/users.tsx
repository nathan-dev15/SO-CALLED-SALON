'use client';
import Link from 'next/link';
import {useState} from 'react';
import {DataTable, Drawer, EmptyState, StatusBadge, istDate, istDateTime, type Column, type RecordRow} from '@salon/ui';
import {AccountStatusBadge, RoleBadge} from '../management/screens';

export const USERS_BASE = '/dashboard/users';
const str = (row: RecordRow, key: string) => String(row.values[key] ?? '');

// Role chips. The backend has no role filter on GET /users (only `search`), so the chip filters the fetched
// page on the client — see page.tsx. Values are the stored role strings.
const ROLE_CHIPS: {value: string; label: string}[] = [
  {value: '', label: 'All'},
  {value: 'customer', label: 'Customer'},
  {value: 'tenant_admin', label: 'Owner'},
  {value: 'stylist', label: 'Stylist'},
  {value: 'super_admin', label: 'Admin'},
];

const kib = (bytes: number) => (Number.isFinite(bytes) ? `${Math.max(1, Math.round(bytes / 1024))} KB` : '—');

/**
 * Users: one screen for every account, with a role-filter chip and a per-account detail drawer. The drawer has
 * read-only Sessions and Files tabs. INTERIM: the backend GET /sessions and GET /files are platform-wide with no
 * owner query param, so the per-user slice is filtered on the client by email — the records carry no stable user
 * id, only an email. A backend follow-up will add a user_id/owner param so this can filter server-side.
 */
export function Users({rows, sessions, files, search, role, basePath = USERS_BASE}: {
  rows: RecordRow[];
  sessions: RecordRow[];
  files: RecordRow[];
  search: string;
  role: string;
  basePath?: string;
}) {
  const columns: Column[] = [
    {key: 'name', label: 'Name'},
    {key: 'email', label: 'Email', render: (r) => <span className="break-all">{str(r, 'email') || '—'}</span>},
    {key: 'role', label: 'Role', render: (r) => <RoleBadge role={str(r, 'role')} />},
    {key: 'status', label: 'Status', render: (r) => <AccountStatusBadge status={str(r, 'status')} />},
    {key: 'created_at', label: 'Joined', render: (r) => istDate(str(r, 'created_at'))},
    {key: '_view', label: 'Detail', render: (r) => <UserDrawer user={r} sessions={sessions} files={files} />},
  ];

  const chipHref = (value: string) => {
    const params = new URLSearchParams();
    if (value) params.set('role', value);
    if (search) params.set('search', search);
    const qs = params.toString();
    return qs ? `${basePath}?${qs}` : basePath;
  };

  return (
    <div className="grid gap-5">
      <div className="grid gap-3">
        <div className="ui-subnav" role="group" aria-label="Filter by role">
          {ROLE_CHIPS.map((chip) => (
            <Link key={chip.label} href={chipHref(chip.value)} aria-current={role === chip.value ? 'true' : undefined} className={`ui-chip ${role === chip.value ? 'ui-chip-active' : ''}`.trimEnd()}>{chip.label}</Link>
          ))}
        </div>
        <form action={basePath} className="flex flex-wrap items-end gap-2" role="search">
          {role && <input type="hidden" name="role" value={role} readOnly />}
          <label className="grid gap-1 text-sm">Search
            <input name="search" type="search" defaultValue={search} placeholder="Name or email" maxLength={80} className="ui-chip" />
          </label>
          <button className="ui-btn ui-btn-primary">Search</button>
          {search && <Link href={role ? `${basePath}?role=${role}` : basePath} className="tap underline">Clear</Link>}
        </form>
      </div>
      {rows.length === 0
        ? <EmptyState title="No accounts match this view." body={search || role ? 'Try a different search or role.' : 'No accounts yet.'} />
        : <DataTable columns={columns} rows={rows} caption="users list" />}
    </div>
  );
}

const matchesEmail = (rows: RecordRow[], key: string, email: string) => {
  const needle = email.trim().toLowerCase();
  return needle ? rows.filter((row) => str(row, key).trim().toLowerCase() === needle) : [];
};

const TABS = ['Details', 'Sessions', 'Files'] as const;
type Tab = (typeof TABS)[number];

function UserDrawer({user, sessions, files}: {user: RecordRow; sessions: RecordRow[]; files: RecordRow[]}) {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<Tab>('Details');
  const name = str(user, 'name');
  const email = str(user, 'email');
  const mySessions = matchesEmail(sessions, 'account_email', email);
  const myFiles = matchesEmail(files, 'owner_email', email);

  const sessionColumns: Column[] = [
    {key: 'audience', label: 'App', render: (r) => str(r, 'audience') || '—'},
    {key: 'started_at', label: 'Started', render: (r) => istDateTime(str(r, 'started_at'))},
    {key: 'expires_at', label: 'Expires', render: (r) => istDateTime(str(r, 'expires_at'))},
    {key: 'revoked', label: 'State', render: (r) => <StatusBadge label={r.values.revoked === true ? 'Revoked' : 'Active'} tone={r.values.revoked === true ? 'muted' : 'ok'} dot />},
  ];
  const fileColumns: Column[] = [
    {key: 'original_name', label: 'File', render: (r) => <span className="break-all">{str(r, 'original_name') || '—'}</span>},
    {key: 'size', label: 'Size', align: 'right', render: (r) => kib(Number(r.values.size))},
    {key: 'status', label: 'Status', render: (r) => <StatusBadge label={str(r, 'status') || '—'} tone="muted" />},
    {key: 'created_at', label: 'Uploaded', render: (r) => istDate(str(r, 'created_at'))},
  ];

  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => { setTab('Details'); setOpen(true); }}>View</button>
      <Drawer open={open} title={name} onClose={() => setOpen(false)}>
        <div role="tablist" aria-label={`${name} detail`} className="ui-subnav">
          {TABS.map((name_) => (
            <button key={name_} type="button" role="tab" id={`tab-${name_}`} aria-selected={tab === name_} aria-controls={`panel-${name_}`} onClick={() => setTab(name_)} className={`ui-chip ${tab === name_ ? 'ui-chip-active' : ''}`.trimEnd()}>{name_}</button>
          ))}
        </div>
        {tab === 'Details' && (
          <div role="tabpanel" id="panel-Details" aria-labelledby="tab-Details">
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
              <dt className="ui-muted">Email</dt><dd className="break-all">{email || '—'}</dd>
              <dt className="ui-muted">Role</dt><dd><RoleBadge role={str(user, 'role')} /></dd>
              <dt className="ui-muted">Status</dt><dd><AccountStatusBadge status={str(user, 'status')} /></dd>
              <dt className="ui-muted">Joined</dt><dd>{istDate(str(user, 'created_at'))}</dd>
            </dl>
          </div>
        )}
        {tab === 'Sessions' && (
          <div role="tabpanel" id="panel-Sessions" aria-labelledby="tab-Sessions">
            {mySessions.length === 0 ? <EmptyState title="No sessions for this account." /> : <DataTable columns={sessionColumns} rows={mySessions} caption="sessions" />}
          </div>
        )}
        {tab === 'Files' && (
          <div role="tabpanel" id="panel-Files" aria-labelledby="tab-Files">
            {myFiles.length === 0 ? <EmptyState title="No uploads for this account." /> : <DataTable columns={fileColumns} rows={myFiles} caption="files" />}
          </div>
        )}
      </Drawer>
    </>
  );
}
