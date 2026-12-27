'use client';
import {ConfirmAction} from '@salon/ui';
import {ListView, type Column} from '../list/list-view';
import styles from '@salon/ui/list.module.css';
import type {Item, ListQuery, ListResult} from '../list/query';
import {deleteEntry} from './actions';
import {EntryDialog} from './entry-dialog';
import {MENUS, PORTALS} from './query';

const str = (item: Item, key: string) => String(item.values[key] ?? '');

const COLUMNS: Column[] = [
  {sort: 'label', label: 'Menu label', className: styles.colWide},
  {sort: 'portal', label: 'Portal', className: styles.colStatus},
  {sort: 'route', label: 'Route', className: styles.colWide},
  {sort: 'order', label: 'Position', className: styles.colPlan},
  {label: 'Status', className: styles.colStatus},
  {label: 'Actions'},
];

export function MenusView({query, result, canWrite}: {query: ListQuery; result: ListResult; canWrite: boolean}) {
  return (
    <ListView config={MENUS} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
      empty={{title: 'No menu entries.', body: 'Add the first one with the button above.'}}
      row={(item: Item) => {
        const label = str(item, 'label');
        const shown = item.values.active === true;
        return (
          <tr key={item.id}>
            <th scope="row">{label}</th>
            <td>{PORTALS[str(item, 'portal')]}</td>
            <td>{str(item, 'route')}</td>
            <td>{str(item, 'position')}</td>
            <td><span className={styles.status} data-status={shown ? 'Active' : 'Inactive'}>{shown ? 'Shown' : 'Hidden'}</span></td>
            {canWrite && (
              <td>
                <div className={styles.actions}>
                  <EntryDialog item={item} className={styles.outline} />
                  <ConfirmAction label="Delete" question={`Delete the ${PORTALS[str(item, 'portal')]} menu entry “${label}”?`} confirmLabel="Yes, delete" formLabel={`Confirm delete ${label}`} action={deleteEntry.bind(null, item.id)} />
                </div>
              </td>
            )}
          </tr>
        );
      }} />
  );
}
