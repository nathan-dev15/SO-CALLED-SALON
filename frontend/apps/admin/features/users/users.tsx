'use client';
import Link from 'next/link';
import {useEffect, useState} from 'react';
import {DataTable, Drawer, EmptyState, StatusBadge, istDate, istDateTime, type Column, type RecordRow} from '@salon/ui';
import {AccountStatusBadge, RoleBadge} from '../management/screens';
import {userFiles, userSessions, type DetailResult} from './actions';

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
 * read-only Sessions and Files tabs, each read per account through the backend's `?user_id=<uuid>` filter when the
 * drawer opens (features/users/actions) rather than sliced from a platform-wide page on the client.
 */
export function Users({rows, search, role, basePath = USERS_BASE}: {
  rows: RecordRow[];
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
    {key: '_view', label: 'Detail', render: (r) => <UserDrawer user={r} />},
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

const TABS = ['Details', 'Sessions', 'Files'] as const;
type Tab = (typeof TABS)[number];

type Load = {state: 'loading'} | {state: 'error'} | {state: 'ready'; rows: RecordRow[]};
const loading: Load = {state: 'loading'};

/** Reads a per-account detail list on demand and renders loading / error / empty / table around it. */
function DetailPanel({tab, load, columns, caption, emptyTitle}: {tab: Tab; load: Load; columns: Column[]; caption: string; emptyTitle: string}) {
  return (
    <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
      {load.state === 'loading' && <p role="status">Loading…</p>}
      {load.state === 'error' && <p role="alert" className="ui-pill-bad">Could not load this list. Try reopening.</p>}
      {load.state === 'ready' && (load.rows.length === 0
        ? <EmptyState title={emptyTitle} />
        : <DataTable columns={columns} rows={load.rows} caption={caption} />)}
    </div>
  );
}

function UserDrawer({user}: {user: RecordRow}) {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<Tab>('Details');
  const [mySessions, setMySessions] = useState<Load>(loading);
  const [myFiles, setMyFiles] = useState<Load>(loading);
  const name = str(user, 'name');
  const email = str(user, 'email');

  // Read this account's sessions and files once each time the drawer opens, keyed on the account id.
  useEffect(() => {
    if (!open) return;
    let active = true;
    setMySessions(loading);
    setMyFiles(loading);
    const apply = (set: (load: Load) => void) => (result: DetailResult) => {
      if (active) set(result.ok ? {state: 'ready', rows: result.rows} : {state: 'error'});
    };
    const fail = (set: (load: Load) => void) => () => { if (active) set({state: 'error'}); };
    userSessions(user.id).then(apply(setMySessions), fail(setMySessions));
    userFiles(user.id).then(apply(setMyFiles), fail(setMyFiles));
    return () => { active = false; };
  }, [open, user.id]);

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
        {tab === 'Sessions' && <DetailPanel tab="Sessions" load={mySessions} columns={sessionColumns} caption="sessions" emptyTitle="No sessions for this account." />}
        {tab === 'Files' && <DetailPanel tab="Files" load={myFiles} columns={fileColumns} caption="files" emptyTitle="No uploads for this account." />}
      </Drawer>
    </>
  );
}
