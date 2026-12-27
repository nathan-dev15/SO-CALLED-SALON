'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {ConfirmAction, Drawer, type ActionResult} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {deleteOffer, saveOffer} from './actions';
import {DISCOUNT_LABELS, OFFERS, STATUS_LABELS, discountText} from './query';

const initial: ActionResult = {ok: false, message: ''};
const str = (item: Item | undefined, key: string) => String(item?.values[key] ?? '');
// The list stylesheet's pill colours, by the name it knows them under.
const TONES: Record<string, string> = {active: 'Active', draft: 'Inactive', paused: 'Pending'};

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Offer', className: styles.colWide},
  {sort: 'eligibility', label: 'Eligibility', className: styles.colName},
  {sort: 'benefit', label: 'Benefit', className: styles.colEmail},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {label: 'Actions'},
];

/** Platform-funded campaigns. A draft can be deleted; anything that has been active stays on record. */
export function OffersView({query, result, canWrite}: {query: ListQuery; result: ListResult; canWrite: boolean}) {
  return (
    <ListView config={OFFERS} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
      empty={{title: 'No offers yet.', body: 'Platform-funded campaigns appear here once you create one.'}}
      row={(item: Item) => <Row key={item.id} item={item} canWrite={canWrite} />} />
  );
}

function Row({item, canWrite}: {item: Item; canWrite: boolean}) {
  const [open, setOpen] = useState(false);
  const name = str(item, 'name');
  const status = str(item, 'status');
  return (
    <tr>
      <th scope="row"><strong>{name}</strong></th>
      <td>{str(item, 'eligibility') || '—'}</td>
      <td>{discountText(str(item, 'discount_type'), str(item, 'value'), (price) => `${price} fixed price`)}</td>
      <td><span className={styles.status} data-status={TONES[status]}>{STATUS_LABELS[status] ?? status}</span></td>
      {canWrite && (
        <td>
          <div className={styles.actions}>
            <button type="button" className={styles.outline} aria-label={`Edit ${name}`} onClick={() => setOpen(true)}>Edit</button>
          </div>
          <Drawer className="ui-modal" open={open} title={`Edit ${name}`} onClose={() => setOpen(false)}>
            <OfferForm item={item} onCancel={() => setOpen(false)} />
            {status === 'draft' && (
              <div className="mt-4">
                <ConfirmAction label="Delete" question={`Delete ${name}? This cannot be undone.`} confirmLabel="Yes, delete" formLabel={`Confirm delete ${name}`} action={deleteOffer.bind(null, item.id)} />
              </div>
            )}
          </Drawer>
        </td>
      )}
    </tr>
  );
}

/** The heading's button and the pop-up it opens. */
export function CreateOffer() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={styles.add} onClick={() => setOpen(true)}><span aria-hidden="true">+</span> Create offer</button>
      <Drawer className="ui-modal" open={open} title="Create offer" onClose={() => setOpen(false)}>
        <OfferForm onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function OfferForm({item, onCancel}: {item?: Item; onCancel: () => void}) {
  const [result, submit, pending] = useActionState(saveOffer.bind(null, item?.id), initial);
  // Submitting from onSubmit keeps the typed values when a save fails.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  // A new offer that was saved stays on screen with its message; a second press would add it again.
  const added = !item && result.ok;
  // A draft can go live; an offer that has run can be paused but is never a draft again.
  const statuses = !item || str(item, 'status') === 'draft' ? ['draft', 'active'] : ['active', 'paused'];
  return (
    <form action={submit} onSubmit={save} aria-label={item ? `Edit ${str(item, 'name')}` : 'Create offer'} className="grid gap-3">
      <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} defaultValue={str(item, 'name')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Eligibility<input name="eligibility" maxLength={255} placeholder="For example Chennai" defaultValue={str(item, 'eligibility')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Discount type
        <select name="discount_type" defaultValue={str(item, 'discount_type') || 'percent'} className="ui-chip">
          {Object.entries(DISCOUNT_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label className="grid gap-1 text-sm">Discount value<input name="value" type="number" min="0" step="0.01" required defaultValue={str(item, 'value')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Start date<input name="starts_on" type="date" required defaultValue={str(item, 'starts_on')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">End date<input name="ends_on" type="date" required defaultValue={str(item, 'ends_on')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Status
        <select name="status" defaultValue={str(item, 'status') || 'draft'} className="ui-chip">
          {statuses.map((value) => <option key={value} value={value}>{STATUS_LABELS[value]}</option>)}
        </select>
      </label>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{added ? 'Close' : 'Cancel'}</button>
        <button disabled={pending || added} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save offer'}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}
