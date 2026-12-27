'use client';
import {useActionState} from 'react';
import {ConfirmAction, istDate, type ActionResult} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {setReviewStatus} from './actions';
import {REVIEWS, STATUS_LABELS} from './query';
import own from './reviews.module.css';

const initial: ActionResult = {ok: false, message: ''};
const str = (item: Item, key: string) => String(item.values[key] ?? '');

const COLUMNS: Column[] = [
  {label: 'Review', className: styles.colWide},
  {sort: 'customer', label: 'Customer', className: styles.colStatus},
  {sort: 'salon', label: 'Salon', className: styles.colStatus},
  {sort: 'rating', label: 'Rating', className: styles.colPlan},
  {sort: 'recent', label: 'Date', className: styles.colId},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {label: 'Actions'},
];

export function ReviewsView({query, result, canWrite}: {query: ListQuery; result: ListResult; canWrite: boolean}) {
  return (
    <ListView config={REVIEWS} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
      empty={{title: 'No reviews yet.', body: 'Customers cannot write reviews yet. Reviews will appear here once they can.'}}
      row={(item: Item) => <Row key={item.id} item={item} canWrite={canWrite} />} />
  );
}

function Row({item, canWrite}: {item: Item; canWrite: boolean}) {
  const hidden = str(item, 'status') === 'hidden';
  const customer = str(item, 'customer_name');
  const salon = str(item, 'salon_name');
  return (
    <tr>
      <th scope="row" className={own.body}>{str(item, 'body') || <small>No written comment</small>}</th>
      <td>{customer}</td>
      <td>{salon}</td>
      <td>{str(item, 'rating')} of 5</td>
      <td>{istDate(str(item, 'created_at'))}</td>
      <td><span className={styles.status} data-status={hidden ? 'Inactive' : 'Active'}>{STATUS_LABELS[str(item, 'status')]}</span></td>
      {canWrite && (
        <td>
          <div className={styles.actions}>
            {hidden ? (
              <Restore id={item.id} />
            ) : (
              <ConfirmAction label="Hide" question={`Hide this review by ${customer} of ${salon}?`} confirmLabel="Yes, hide" formLabel={`Confirm hide review by ${customer}`} action={setReviewStatus.bind(null, item.id, 'hidden')} />
            )}
          </div>
        </td>
      )}
    </tr>
  );
}

/** The button is disabled while it runs, so a second click sends nothing. */
function Restore({id}: {id: string}) {
  const [result, submit, pending] = useActionState(setReviewStatus.bind(null, id, 'visible'), initial);
  return (
    <form action={() => submit()} className="grid justify-items-end gap-1">
      <button disabled={pending} className={styles.outline}>{pending ? 'Working…' : 'Restore'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
