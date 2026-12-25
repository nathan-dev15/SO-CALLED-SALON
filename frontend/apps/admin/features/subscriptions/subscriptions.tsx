'use client';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {DataTable, Drawer, EmptyState, StatusBadge, type Column, type Mutation, type RecordRow, type Tone} from '@salon/ui';

export type Option = {id: string; label: string};

const tones: Record<string, Tone> = {active: 'ok', trial: 'info', suspended: 'bad'};
const str = (row: RecordRow, key: string) => String(row.values[key] ?? '');

/**
 * Subscriptions: what every salon is on, and put a salon on a plan. The old assign form was two free-text UUID
 * boxes for ids the portal never shows (UX plan G17); this feeds both from `<select>`s — salons from
 * `/admin/tenants`, plans from `/admin/plans`. A per-row "Change plan" prefills the salon, since the row id is
 * the tenant id. The save is the shared `mutate` subscriptions action, which POSTs `{values:{tenant_id,plan_id}}`.
 */
export function Subscriptions({rows, salons, plans, action, canWrite}: {rows: RecordRow[]; salons: Option[]; plans: Option[]; action: Mutation; canWrite: boolean}) {
  const columns: Column[] = [
    {key: 'tenant_name', label: 'Salon', render: (r) => str(r, 'tenant_name') || '—'},
    {key: 'plan_name', label: 'Plan', render: (r) => str(r, 'plan_name') || '— no plan'},
    {key: 'subscription_status', label: 'Status', render: (r) => <StatusBadge label={str(r, 'subscription_status') === 'trial' ? 'Trial' : (str(r, 'subscription_status') || 'Trial').replace(/^\w/, (c) => c.toUpperCase())} tone={tones[str(r, 'subscription_status')] ?? 'muted'} dot />},
  ];
  if (canWrite) columns.push({key: '_change', label: 'Plan', render: (r) => <ChangePlan tenantId={r.id} salon={str(r, 'tenant_name')} plans={plans} action={action} />});

  return (
    <div className="grid gap-5">
      {canWrite && plans.length > 0 && <AssignForm salons={salons} plans={plans} action={action} />}
      {canWrite && plans.length === 0 && <p className="ui-muted">Add a plan before assigning a subscription.</p>}
      {rows.length === 0 ? <EmptyState title="No salons yet." body="The list has one row per salon." /> : <DataTable columns={columns} rows={rows} caption="subscriptions list" />}
    </div>
  );
}

function PlanSelect({plans, defaultValue}: {plans: Option[]; defaultValue?: string}) {
  return (
    <select name="plan_id" required defaultValue={defaultValue ?? ''} className="ui-chip">
      <option value="" disabled>Select a plan…</option>
      {plans.map((plan) => <option key={plan.id} value={plan.id}>{plan.label}</option>)}
    </select>
  );
}

function useAssign(action: Mutation) {
  const [message, submit, pending] = useActionState(action, '');
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return {message, submit, pending, save};
}

function AssignForm({salons, plans, action}: {salons: Option[]; plans: Option[]; action: Mutation}) {
  const {message, submit, pending, save} = useAssign(action);
  return (
    <form action={submit} onSubmit={save} aria-label="Assign a plan" className="grid max-w-xl gap-3 rounded-xl border border-[color:var(--line)] p-4">
      <h2 className="ui-display text-lg font-bold">Assign a plan</h2>
      <label className="grid gap-1 text-sm">Salon
        <select name="tenant_id" required defaultValue="" className="ui-chip">
          <option value="" disabled>Select a salon…</option>
          {salons.map((salon) => <option key={salon.id} value={salon.id}>{salon.label}</option>)}
        </select>
      </label>
      <label className="grid gap-1 text-sm">Plan<PlanSelect plans={plans} /></label>
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Assign plan'}</button>
      <p role="status">{message}</p>
    </form>
  );
}

function ChangePlan({tenantId, salon, plans, action}: {tenantId: string; salon: string; plans: Option[]; action: Mutation}) {
  const [open, setOpen] = useState(false);
  const {message, submit, pending, save} = useAssign(action);
  if (plans.length === 0) return <span className="ui-muted">—</span>;
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => setOpen(true)}>Change plan</button>
      <Drawer open={open} title={`Change plan for ${salon}`} onClose={() => setOpen(false)}>
        <form action={submit} onSubmit={save} aria-label={`Change plan for ${salon}`} className="grid gap-3">
          <input type="hidden" name="tenant_id" value={tenantId} readOnly />
          <label className="grid gap-1 text-sm">Plan<PlanSelect plans={plans} /></label>
          <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save plan'}</button>
          <p role="status">{message}</p>
        </form>
      </Drawer>
    </>
  );
}
