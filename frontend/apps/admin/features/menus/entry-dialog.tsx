'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {Drawer, type ActionResult} from '@salon/ui';
import type {Item} from '../list/query';
import {saveEntry} from './actions';
import {PORTALS} from './query';

const initial: ActionResult = {ok: false, message: ''};

/** A button and the pop-up it opens: a new entry without `item`, otherwise that entry's details. */
export function EntryDialog({item, className}: {item?: Item; className?: string | undefined}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} aria-label={item ? `Edit ${item.values.label}` : undefined} onClick={() => setOpen(true)}>
        {item ? 'Edit' : <><span aria-hidden="true">+ </span>Add entry</>}
      </button>
      <Drawer className="ui-modal" open={open} title={item ? 'Edit menu entry' : 'Add a menu entry'} onClose={() => setOpen(false)}>
        <EntryForm item={item} onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function EntryForm({item, onCancel}: {item: Item | undefined; onCancel: () => void}) {
  const [result, submit, pending] = useActionState(saveEntry.bind(null, item?.id), initial);
  // Submitting from onSubmit keeps the typed values when a save fails.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  const value = (key: string, fallback: string) => String(item?.values[key] ?? fallback);
  // A new entry that was saved stays on screen with its message; a second press would add it again.
  const added = !item && result.ok;
  return (
    <form action={submit} onSubmit={save} aria-label={item ? 'Edit menu entry' : 'Add a menu entry'} className="grid gap-3">
      <label className="grid gap-1 text-sm">Portal
        <select name="portal" required defaultValue={value('portal', 'customer')} className="ui-chip">
          {Object.entries(PORTALS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      <label className="grid gap-1 text-sm">Label<input name="label" required maxLength={60} defaultValue={value('label', '')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Route<input name="route" required maxLength={120} pattern="/([a-z0-9\-]+(/[a-z0-9\-]+)*)?" data-error="Start with / and use small letters, numbers and hyphens." defaultValue={value('route', '')} placeholder="/partner/reports" className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Position<input name="position" type="number" min="0" max="999" step="1" required defaultValue={value('position', '0')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Status
        <select name="active" defaultValue={value('active', 'true')} className="ui-chip">
          <option value="true">Shown</option>
          <option value="false">Hidden</option>
        </select>
      </label>
      <p className="ui-muted">Saved as a record. The portals do not read it yet.</p>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{result.ok ? 'Close' : 'Cancel'}</button>
        <button disabled={pending || added} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : item ? 'Save' : 'Add entry'}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}
