'use client';
import {ConfirmAction} from '@salon/ui';
import {ListView, type Column} from '../list/list-view';
import styles from '@salon/ui/list.module.css';
import type {Item, ListQuery, ListResult} from '../list/query';
import {deleteCategory} from './actions';
import {CategoryDialog} from './category-dialog';
import {TENANT_CATEGORIES} from './query';

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Category', className: styles.colWide},
  {sort: 'tenants', label: 'Tenants', className: styles.colPlan},
  {sort: 'order', label: 'Order', className: styles.colPlan},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {label: 'Actions'},
];

export function TenantCategoriesView({query, result, canWrite}: {query: ListQuery; result: ListResult; canWrite: boolean}) {
  return (
    <ListView config={TENANT_CATEGORIES} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
      empty={{title: 'No categories.', body: 'Add the first one with the button above.'}}
      row={(item: Item) => {
        const name = String(item.values.name ?? '');
        const state = item.values.active === true ? 'Active' : 'Inactive';
        return (
          <tr key={item.id}>
            <th scope="row">
              <span className="inline-flex items-center gap-3">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {item.values.image_upload_id ? <img src={`/public/uploads/${item.values.image_upload_id}`} alt="" className="h-10 w-10 rounded-lg object-cover" /> : null}
                {name}
              </span>
            </th>
            <td>{String(item.values.tenants ?? 0)}</td>
            <td>{String(item.values.position ?? '')}</td>
            <td><span className={styles.status} data-status={state}>{state}</span></td>
            {canWrite && (
              <td>
                <div className={styles.actions}>
                  <CategoryDialog item={item} className={styles.outline} />
                  <ConfirmAction label="Delete" question={`Delete the category “${name}”?`} confirmLabel="Yes, delete" formLabel={`Confirm delete ${name}`} action={deleteCategory.bind(null, item.id)} />
                </div>
              </td>
            )}
          </tr>
        );
      }} />
  );
}
