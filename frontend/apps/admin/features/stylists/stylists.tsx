'use client';
import {istDate} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {STYLISTS} from './query';

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Stylist', className: styles.colName},
  {sort: 'salon', label: 'Salon', className: styles.colWide},
  {sort: 'branches', label: 'Branches', className: styles.colStatus},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {sort: 'recent', label: 'Joined', className: styles.colId},
];

/** Every salon's stylists. Read-only: each salon manages its own. */
export function StylistsView({query, result}: {query: ListQuery; result: ListResult}) {
  return (
    <ListView config={STYLISTS} query={query} result={result} columns={COLUMNS}
      empty={{title: 'No stylists yet.', body: 'Stylists appear here once salons add them.'}}
      row={(stylist: Item) => {
        const status = stylist.values.active === false ? 'Inactive' : 'Active';
        return (
          <tr key={stylist.id}>
            <th scope="row"><strong>{String(stylist.values.name ?? '')}</strong></th>
            <td>{String(stylist.values.salon_name || '—')}</td>
            <td>{String(stylist.values.branch_count ?? 0)}</td>
            <td><span className={styles.status} data-status={status}>{status}</span></td>
            <td>{istDate(String(stylist.values.created_at ?? ''))}</td>
          </tr>
        );
      }} />
  );
}
