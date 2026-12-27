'use client';

import Link from 'next/link';
import {useState} from 'react';
import {Popover} from '../../components/popover';
import {Dots} from '../list/icons';
import styles from '../list/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {ManageDrawer, VerificationDrawer, type CategoryOption} from './drawers';
import {STATUS_LABELS, TENANTS} from './query';

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Shop', className: styles.colName},
  {sort: 'email', label: 'Owner email', className: styles.colEmail},
  {sort: 'plan', label: 'Plan', className: styles.colPlan},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {sort: 'id', label: 'Tenant ID', className: styles.colId},
  {label: 'Actions'},
];

export function TenantsView({query, result, canWrite, categories = []}: {query: ListQuery; result: ListResult; canWrite: boolean; categories?: CategoryOption[]}) {
  return (
    <ListView config={TENANTS} query={query} result={result} columns={COLUMNS}
      empty={{title: 'No salons yet.', body: 'Create the first one to invite its owner.'}}
      row={(tenant: Item) => <Row key={tenant.id} tenant={tenant} canWrite={canWrite} categories={categories} />} />
  );
}

function Row({ tenant, canWrite, categories }: { tenant: Item; canWrite: boolean; categories: CategoryOption[] }) {
  // Kept here, not in the menu: the menu's contents are removed when it closes.
  const [drawer, setDrawer] = useState<'manage' | 'verification' | null>(null);
  const value = (key: string) => String(tenant.values[key] ?? '');
  const name = value('name');
  const place = [value('area'), value('city')].filter(Boolean).join(', ') || 'No address yet';
  const status = value('status');
  const label = STATUS_LABELS[status] ?? status;
  const id = encodeURIComponent(tenant.id);
  return (
    <tr>
      <th scope="row">
        <strong>{name}</strong>
        <small>{place} · {value('postal_code') ? `PIN ${value('postal_code')}` : 'PIN pending'}</small>
      </th>
      <td>
        {value('owner_email') || '—'}
        {value('owner_status') === 'invited' && <small>Invited, not yet accepted</small>}
        {value('owner_status') === 'temporary' && <small>Temporary password, not yet changed</small>}
      </td>
      <td>{value('plan') || 'No plan'}</td>
      <td><span className={styles.status} data-status={label}>{label}</span></td>
      {/* The first part of the salon's real id, short enough to read out. */}
      <td><code>{tenant.id.slice(0, 8).toUpperCase()}</code></td>
      <td>
        <div className={styles.actions}>
          {canWrite && <button type="button" className={styles.outline} aria-label={`Manage ${name}`} onClick={() => setDrawer('manage')}>Manage</button>}
          <Popover className={styles.more!} label={`More actions for ${name}`} width={180} height={160} align="right" trigger={<Dots />}>
            {(close) => (
              <div className={styles.options}>
                <Link href={`/dashboard/appointments?salon=${id}`} prefetch={false} className={styles.option}>Bookings</Link>
                {canWrite && <button type="button" className={styles.option} onClick={() => { close(); setDrawer('verification'); }}>Verification</button>}
                <Link href={`/dashboard/audit?salon=${id}`} prefetch={false} className={styles.option}>Activity</Link>
              </div>
            )}
          </Popover>
        </div>
        {canWrite && (
          <>
            <ManageDrawer categories={categories} row={tenant} open={drawer === 'manage'} onClose={() => setDrawer(null)} />
            <VerificationDrawer row={tenant} open={drawer === 'verification'} onClose={() => setDrawer(null)} />
          </>
        )}
      </td>
    </tr>
  );
}

