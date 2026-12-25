'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {ConfirmAction, DataTable, Drawer, EmptyState, StatusBadge, istDate, type ActionResult, type Column, type RecordRow} from '@salon/ui';
import {createCategory, renameCategory, setCategoryActive} from './actions';

const initial: ActionResult = {ok: false, message: ''};
const str = (row: RecordRow, key: string) => String(row.values[key] ?? '');

/**
 * Global service categories: the taxonomy every salon picks from. List, create, rename and retire. There is no
 * delete control — the API answers 405, because services point at a category; retiring (`active: false`) hides
 * it from the owner screens without touching anything already booked. Retired rows stay listed with their badge.
 */
export function Categories({rows, canWrite}: {rows: RecordRow[]; canWrite: boolean}) {
  const columns: Column[] = [
    {key: 'name', label: 'Name'},
    {key: 'description', label: 'Description', render: (r) => str(r, 'description') || '—'},
    {key: 'active', label: 'Status', render: (r) => <StatusBadge label={r.values.active === false ? 'Retired' : 'Active'} tone={r.values.active === false ? 'muted' : 'ok'} dot />},
    {key: 'services', label: 'Services', align: 'right'},
  ];
  if (canWrite) columns.push({key: '_manage', label: 'Manage', render: (r) => <Manage row={r} />});

  return (
    <div className="grid gap-5">
      {canWrite && <CreateForm />}
      {rows.length === 0
        ? <EmptyState title="No categories yet." body="Salons cannot group their services until you add one." />
        : <DataTable columns={columns} rows={rows} caption="categories list" />}
    </div>
  );
}

function useResult(action: (previous: ActionResult, form: FormData) => Promise<ActionResult>) {
  const [result, submit, pending] = useActionState(action, initial);
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return {result, submit, pending, save};
}

function CreateForm() {
  const {result, submit, pending, save} = useResult(createCategory);
  return (
    <form action={submit} onSubmit={save} aria-label="Add category" className="grid max-w-xl gap-2 rounded-xl border border-[color:var(--line)] p-4">
      <h2 className="ui-display text-lg font-bold">Add a category</h2>
      <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Description<input name="description" maxLength={500} className="ui-chip" /></label>
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Create category'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

function Manage({row}: {row: RecordRow}) {
  const [open, setOpen] = useState(false);
  const retired = row.values.active === false;
  const name = str(row, 'name');
  const {result, submit, pending, save} = useResult(renameCategory.bind(null, row.id));
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => setOpen(true)}>Rename</button>
      {retired
        ? <RestoreButton id={row.id} name={name} />
        : <ConfirmAction label="Retire" question={`Retire ${name}? Salons will no longer be able to file new services under it.`} confirmLabel="Yes, retire" formLabel={`Confirm retire ${name}`} action={setCategoryActive.bind(null, row.id, false)} />}
      <Drawer open={open} title={`Rename ${name}`} onClose={() => setOpen(false)}>
        <form action={submit} onSubmit={save} aria-label={`Rename ${name}`} className="grid gap-3">
          <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} defaultValue={name} className="ui-chip" /></label>
          <label className="grid gap-1 text-sm">Description<input name="description" maxLength={500} defaultValue={str(row, 'description')} className="ui-chip" /></label>
          <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save'}</button>
          <p role="status">{result.message}</p>
        </form>
      </Drawer>
    </div>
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
