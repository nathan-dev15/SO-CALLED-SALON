'use client';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent} from 'react';
import {ConfirmAction, Drawer, istDate, type ActionResult} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {createCategory, renameCategory, setCategoryActive} from './actions';
import {CATEGORIES, type GstOption} from './query';

const initial: ActionResult = {ok: false, message: ''};
const str = (item: Item, key: string) => String(item.values[key] ?? '');

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Category', className: styles.colWide},
  {sort: 'status', label: 'Status', className: styles.colStatus},
  {sort: 'services', label: 'Services', className: styles.colStatus},
  {label: 'GST', className: styles.colStatus},
  {sort: 'recent', label: 'Added', className: styles.colId},
  {label: 'Actions'},
];

/** A "GST code" selector: a "None" choice plus each active salon-service code. The edit form preselects the
    code the category currently carries by matching its six-digit code, since the row carries the code, not its id. */
function GstField({codes, current}: {codes: GstOption[]; current?: string}) {
  const selected = current ? codes.find((option) => option.code === current)?.id ?? '' : '';
  return (
    <label className="grid gap-1 text-sm">GST code
      <select name="gst_code_id" defaultValue={selected} className="ui-chip">
        <option value="">None</option>
        {codes.map((option) => <option key={option.id} value={option.id}>{option.code} — {option.name}</option>)}
      </select>
    </label>
  );
}

/**
 * Global service categories: the taxonomy every salon picks from. There is no delete control — the API answers
 * 405, because services point at a category; retiring (`active: false`) hides it from the owner screens without
 * touching anything already booked. Retired rows stay listed with their badge.
 */
export function CategoriesView({query, result, canWrite, gstCodes = []}: {query: ListQuery; result: ListResult; canWrite: boolean; gstCodes?: GstOption[]}) {
  return (
    <ListView config={CATEGORIES} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
      empty={{title: 'No categories yet.', body: 'Salons cannot group their services until you add one.'}}
      row={(item: Item) => <Row key={item.id} item={item} canWrite={canWrite} gstCodes={gstCodes} />} />
  );
}

function Row({item, canWrite, gstCodes}: {item: Item; canWrite: boolean; gstCodes: GstOption[]}) {
  const [open, setOpen] = useState(false);
  const retired = item.values.active === false;
  const name = str(item, 'name');
  const label = retired ? 'Retired' : 'Active';
  return (
    <tr>
      <th scope="row">
        <strong>{name}</strong>
        <small>{str(item, 'description') || 'No description'}</small>
      </th>
      <td><span className={styles.status} data-status={label}>{label}</span></td>
      <td>{str(item, 'services')}</td>
      <td>{str(item, 'gst_code') || '—'}</td>
      <td>{istDate(str(item, 'created_at'))}</td>
      {canWrite && (
        <td>
          <div className={styles.actions}>
            <button type="button" className={styles.outline} aria-label={`Manage ${name}`} onClick={() => setOpen(true)}>Manage</button>
          </div>
          <Drawer open={open} title={name} onClose={() => setOpen(false)}>
            <RenameForm item={item} gstCodes={gstCodes} />
            <div className="mt-4">
              {retired
                ? <RestoreButton id={item.id} name={name} />
                : <ConfirmAction label="Retire" question={`Retire ${name}? Salons will no longer be able to file new services under it.`} confirmLabel="Yes, retire" formLabel={`Confirm retire ${name}`} action={setCategoryActive.bind(null, item.id, false)} />}
            </div>
          </Drawer>
        </td>
      )}
    </tr>
  );
}

/** Submitting from onSubmit keeps the typed values when a save fails. The button is disabled while the save
    runs, so clicking again sends nothing. */
function useResult(action: (previous: ActionResult, form: FormData) => Promise<ActionResult>) {
  const [result, submit, pending] = useActionState(action, initial);
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return {result, submit, pending, save};
}

/** The heading's button and the drawer it opens. */
export function AddCategory({gstCodes = []}: {gstCodes?: GstOption[]}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={styles.add} onClick={() => setOpen(true)}><span aria-hidden="true">+</span> Add category</button>
      <Drawer open={open} title="Add a category" onClose={() => setOpen(false)}>
        <CreateForm gstCodes={gstCodes} />
      </Drawer>
    </>
  );
}

function CreateForm({gstCodes}: {gstCodes: GstOption[]}) {
  const {result, submit, pending, save} = useResult(createCategory);
  const form = useRef<HTMLFormElement>(null);
  // Emptied only once the save succeeded, ready for the next one.
  useEffect(() => { if (result.ok) form.current?.reset(); }, [result]);
  return (
    <form ref={form} action={submit} onSubmit={save} aria-label="Add category" className="grid gap-3">
      <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Description<input name="description" maxLength={500} className="ui-chip" /></label>
      <GstField codes={gstCodes} />
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Create category'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

function RenameForm({item, gstCodes}: {item: Item; gstCodes: GstOption[]}) {
  const name = str(item, 'name');
  const {result, submit, pending, save} = useResult(renameCategory.bind(null, item.id));
  return (
    <form action={submit} onSubmit={save} aria-label={`Rename ${name}`} className="grid gap-3">
      <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} defaultValue={name} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Description<input name="description" maxLength={500} defaultValue={str(item, 'description')} className="ui-chip" /></label>
      <GstField codes={gstCodes} current={str(item, 'gst_code')} />
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

function RestoreButton({id, name}: {id: string; name: string}) {
  const [result, submit, pending] = useActionState((previous: ActionResult) => setCategoryActive(id, true, previous), initial);
  return (
    <form action={submit} aria-label={`Restore ${name}`} className="grid justify-items-start gap-1">
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Working…' : 'Restore'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
