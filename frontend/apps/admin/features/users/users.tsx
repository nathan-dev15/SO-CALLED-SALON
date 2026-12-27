'use client';
import {useEffect, useState} from 'react';
import {DataTable, Drawer, EmptyState, StatusBadge, istDate, istDateTime, type Column, type RecordRow} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {ListView, type Column as ListColumn} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {AccountStatusBadge, RoleBadge} from '../management/screens';
import {userFiles, userSessions, type DetailResult} from './actions';
import {ROLE_LABELS, USERS, USER_STATUS_LABELS} from './query';

const str = (row: RecordRow, key: string) => String(row.values[key] ?? '');
const kib = (bytes: number) => (Number.isFinite(bytes) ? `${Math.max(1, Math.round(bytes / 1024))} KB` : '—');

const COLUMNS: ListColumn[] = [
  {sort: 'name', label: 'Name', className: styles.colEmail},
  {sort: 'email', label: 'Email', className: styles.colName},
  {sort: 'role', label: 'Role', className: styles.colStatus},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {sort: 'recent', label: 'Joined', className: styles.colId},
  {label: 'Actions'},
];

/**
 * Users: every account, with a per-account detail drawer. The drawer has read-only Sessions and Files tabs,
 * each read per account through the backend's `?user_id=<uuid>` filter when the drawer opens.
 */
export function UsersView({query, result}: {query: ListQuery; result: ListResult}) {
  return (
    <ListView config={USERS} query={query} result={result} columns={COLUMNS}
      empty={{title: 'No accounts yet.', body: 'Accounts appear here as people register.'}}
      row={(user: Item) => <Row key={user.id} user={user} />} />
  );
}

function Row({user}: {user: Item}) {
  const role = str(user, 'role');
  const status = USER_STATUS_LABELS[str(user, 'status')] ?? str(user, 'status');
  return (
    <tr>
      <th scope="row"><strong>{str(user, 'name')}</strong></th>
      <td>{str(user, 'email') || '—'}</td>
      <td>{ROLE_LABELS[role] ?? role}</td>
      <td><span className={styles.status} data-status={status}>{status}</span></td>
      <td>{istDate(str(user, 'created_at'))}</td>
      <td><div className={styles.actions}><UserDrawer user={user} /></div></td>
    </tr>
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
      <button type="button" className={styles.outline} aria-label={`View ${name}`} onClick={() => { setTab('Details'); setOpen(true); }}>View</button>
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
              <dt className="ui-muted">Role</dt><dd><RoleBadge role={str(user, 'role').toLowerCase()} /></dd>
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
