'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {Drawer, type ActionResult} from '@salon/ui';
import {saveSlab} from './actions';
import type {Slab} from './read';
import styles from './fees.module.css';

const initial: ActionResult = {ok: false, message: ''};

/** A button and the pop-up it opens: a new slab without `slab`, otherwise that slab's details. */
export function SlabDialog({slab, number, className}: {slab?: Slab; number?: number; className?: string | undefined}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} aria-label={slab ? `Edit fee for slab ${number}` : undefined} onClick={() => setOpen(true)}>
        {slab ? 'Edit fee' : <><span aria-hidden="true">+ </span>Add slab</>}
      </button>
      <Drawer className="ui-modal" open={open} title={slab ? `Edit slab ${number}` : 'Add a slab'} onClose={() => setOpen(false)}>
        <SlabForm slab={slab} onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function SlabForm({slab, onCancel}: {slab: Slab | undefined; onCancel: () => void}) {
  const [result, submit, pending] = useActionState(saveSlab.bind(null, slab?.id), initial);
  // Submitting from onSubmit keeps the typed values when a save fails.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  const zero = slab !== undefined && Number(slab.values.from_amount) === 0;
  // A new slab that was saved stays on screen with its message; a second press would add it again.
  const added = !slab && result.ok;
  return (
    <form action={submit} onSubmit={save} aria-label={slab ? 'Edit slab' : 'Add a slab'} className="grid gap-3">
      <label className="grid gap-1 text-sm">Starting amount (₹)<input name="from_amount" type="number" min="0" max="99999999.99" step="0.01" required disabled={zero} defaultValue={slab?.values.from_amount} className="ui-chip" /></label>
      {zero && <p className={styles.hint}>The first slab always starts at ₹0.</p>}
      <label className="grid gap-1 text-sm">Fee (₹)<input name="fee" type="number" min="0" max="99999999.99" step="0.01" required defaultValue={slab?.values.fee} className="ui-chip" /></label>
      <p className={styles.hint}>Saved as configuration only. Nothing is charged.</p>
      <div className={styles.dialogButtons}>
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{result.ok ? 'Close' : 'Cancel'}</button>
        <button disabled={pending || added} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : slab ? 'Save' : 'Add slab'}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}
