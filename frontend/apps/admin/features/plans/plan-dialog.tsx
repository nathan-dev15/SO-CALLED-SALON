'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {Drawer, termLabel, type ActionResult, type RecordRow} from '@salon/ui';
import {savePlan} from './actions';
import styles from './plans.module.css';

const initial: ActionResult = {ok: false, message: ''};
const TERMS = ['monthly', 'quarterly', 'half_yearly', 'yearly'];

/** A button and the pop-up it opens: a new plan without `plan`, otherwise that plan's details. */
export function PlanDialog({plan, label, className}: {plan?: RecordRow; label: string; className?: string | undefined}) {
  const [open, setOpen] = useState(false);
  const name = String(plan?.values.name ?? '');
  return (
    <>
      <button type="button" className={className} aria-label={plan ? `${label}: ${name}` : undefined} onClick={() => setOpen(true)}>
        {!plan && <span aria-hidden="true">+ </span>}{label}
      </button>
      <Drawer className="ui-modal" open={open} title={plan ? `Edit ${name}` : 'Add a plan'} onClose={() => setOpen(false)}>
        <PlanForm plan={plan} onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function PlanForm({plan, onCancel}: {plan: RecordRow | undefined; onCancel: () => void}) {
  const [result, submit, pending] = useActionState(savePlan.bind(null, plan?.id), initial);
  // Submitting from onSubmit keeps the typed values when a save fails.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  const value = (key: string) => String(plan?.values[key] ?? '');
  // A new plan that was saved stays on screen with its message; a second press would add it again.
  const added = !plan && result.ok;
  return (
    <form action={submit} onSubmit={save} aria-label={plan ? `Edit ${value('name')}` : 'Add a plan'} className="grid gap-3">
      <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} defaultValue={value('name')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Short description<input name="description" maxLength={500} defaultValue={value('description')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Total price (₹, 0 for free)<input name="price" type="number" min="0" step="0.01" required defaultValue={value('price')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Term
        <select name="billing_interval" defaultValue={value('billing_interval') || 'yearly'} className="ui-chip">
          {TERMS.map((term) => <option key={term} value={term}>{termLabel(term)}</option>)}
        </select>
      </label>
      {plan && (
        <>
          <label className="grid gap-1 text-sm">Status
            <select name="active" defaultValue={plan.values.active === false ? 'false' : 'true'} className="ui-chip">
              <option value="true">Active</option>
              <option value="false">Retired</option>
            </select>
          </label>
          <p className={styles.warning}>Changes apply to every salon on this plan.</p>
        </>
      )}
      <div className={styles.dialogButtons}>
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{added ? 'Close' : 'Cancel'}</button>
        <button disabled={pending || added} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : plan ? 'Save' : 'Add plan'}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}
