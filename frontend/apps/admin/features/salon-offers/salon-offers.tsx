'use client';
import {useActionState} from 'react';
import {ConfirmAction, type ActionResult} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {discountText} from '../offers/query';
import {setModeration} from './actions';
import {SALON_OFFERS, STATUS_LABELS} from './query';

const str = (item: Item, key: string) => String(item.values[key] ?? '');
// The list stylesheet's pill colours, by the name it knows them under.
const TONES: Record<string, string> = {active: 'Active', draft: 'Inactive', paused: 'Pending', blocked: 'Suspended'};

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Offer', className: styles.colName},
  {label: 'Services', className: styles.colEmail},
  {sort: 'price', label: 'Offer price', className: styles.colStatus},
  {sort: 'validity', label: 'Validity', className: styles.colEmail},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {label: 'Actions'},
];

/** Salons' own offers. Super Admin blocks and unblocks them, and never creates or edits one. */
export function SalonOffersView({query, result, canWrite}: {query: ListQuery; result: ListResult; canWrite: boolean}) {
  return (
    <ListView config={SALON_OFFERS} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
      empty={{title: 'No salon offers yet.', body: 'Salons cannot create offers yet, so there is nothing to review.'}}
      row={(item: Item) => <Row key={item.id} item={item} canWrite={canWrite} />} />
  );
}

function Row({item, canWrite}: {item: Item; canWrite: boolean}) {
  const name = str(item, 'name');
  const blocked = str(item, 'moderation') === 'blocked';
  const status = blocked ? 'blocked' : str(item, 'status');
  return (
    <tr>
      <th scope="row">
        <strong>{name}</strong>
        <small>{str(item, 'salon_name')}</small>
      </th>
      <td>{str(item, 'services') || '—'}</td>
      <td>{discountText(str(item, 'discount_type'), str(item, 'value'), (price) => price)}</td>
      <td>{`${str(item, 'starts_on')} – ${str(item, 'ends_on')}`}</td>
      <td><span className={styles.status} data-status={TONES[status]}>{STATUS_LABELS[status] ?? status}</span></td>
      {canWrite && (
        <td>
          <div className={styles.actions}>
            {blocked
              ? <UnblockButton id={item.id} name={name} />
              : <ConfirmAction label="Block" question={`Block ${name}? Customers will no longer see it.`} confirmLabel="Yes, block" formLabel={`Confirm block ${name}`} action={setModeration.bind(null, item.id, 'blocked')} />}
          </div>
        </td>
      )}
    </tr>
  );
}

function UnblockButton({id, name}: {id: string; name: string}) {
  const [result, submit, pending] = useActionState((previous: ActionResult) => setModeration(id, 'approved', previous), {ok: false, message: ''});
  return (
    <form action={submit} aria-label={`Unblock ${name}`} className="grid justify-items-end gap-1">
      <button disabled={pending} className={styles.outline} aria-label={`Unblock ${name}`}>{pending ? 'Working…' : 'Unblock'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
