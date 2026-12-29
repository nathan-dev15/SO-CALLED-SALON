'use client';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent} from 'react';
import {ConfirmAction, Drawer, type ActionResult} from '@salon/ui';
import styles from '@salon/ui/list.module.css';
import {createGstCode, deleteGstCode, editGstCode, setGstCodeActive} from './actions';
import type {GstCode} from './query';

const initial: ActionResult = {ok: false, message: ''};
const USE: Record<string, string> = {salon_service: 'Salon service', platform_fee: 'Platform fee'};

/**
 * Every GST service code the Super Admin keeps. Configuration only — these are not applied to any booking,
 * invoice or subscription. Retiring (`active: false`) hides a code from the category picker; a code a
 * category still points at cannot be retired, repurposed or deleted (the backend answers 409).
 */
export function GstCodesView({codes, canWrite}: {codes: GstCode[]; canWrite: boolean}) {
  if (codes.length === 0) {
    return (
      <div className={styles.empty}>
        <h2>No GST codes yet.</h2>
        <p>Add one so service categories can carry a GST rate.</p>
      </div>
    );
  }
  return (
    <div className={styles.tableCard}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Code</th>
            <th scope="col">Name</th>
            <th scope="col">Rate</th>
            <th scope="col">Used for</th>
            <th scope="col">ITC</th>
            <th scope="col">Status</th>
            {canWrite && <th scope="col">Actions</th>}
          </tr>
        </thead>
        <tbody>
          {codes.map((code) => (
            <Row key={code.id} code={code} canWrite={canWrite} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Row({code, canWrite}: {code: GstCode; canWrite: boolean}) {
  const [open, setOpen] = useState(false);
  const {code: number, name, rate, used_for: used, itc_allowed: itc, active} = code.values;
  const status = active ? 'Active' : 'Retired';
  return (
    <tr>
      <th scope="row">{number}</th>
      <td>{name}</td>
      <td>{rate}%</td>
      <td>{USE[used]}</td>
      <td>{itc ? 'Yes' : 'No'}</td>
      <td><span className={styles.status} data-status={status}>{status}</span></td>
      {canWrite && (
        <td>
          <div className={styles.actions}>
            <button type="button" className={styles.outline} aria-label={`Manage ${number}`} onClick={() => setOpen(true)}>Manage</button>
          </div>
          <Drawer open={open} title={number} onClose={() => setOpen(false)}>
            <EditForm code={code} />
            <div className="mt-4 grid gap-3">
              {active
                ? <ConfirmAction label="Retire" question={`Retire ${number} (${name})? The category picker will stop offering it. A code a category uses cannot be retired.`} confirmLabel="Yes, retire" formLabel={`Confirm retire ${number}`} action={setGstCodeActive.bind(null, code.id, false)} />
                : <RestoreButton id={code.id} number={number} />}
              <ConfirmAction label="Delete" question={`Delete ${number} (${name})? This cannot be undone. A code a category uses cannot be deleted.`} confirmLabel="Yes, delete" formLabel={`Confirm delete ${number}`} action={deleteGstCode.bind(null, code.id)} />
            </div>
          </Drawer>
        </td>
      )}
    </tr>
  );
}

/** Keeps the typed values when a save fails; disables the button while the save runs. */
function useResult(action: (previous: ActionResult, form: FormData) => Promise<ActionResult>) {
  const [result, submit, pending] = useActionState(action, initial);
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return {result, submit, pending, save};
}

function Fields({code}: {code?: GstCode}) {
  const v = code?.values;
  return (
    <>
      <label className="grid gap-1 text-sm">Code<input name="code" required inputMode="numeric" pattern="\d{6}" maxLength={6} defaultValue={v?.code} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} defaultValue={v?.name} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Description<input name="description" maxLength={500} defaultValue={v?.description} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Rate (%)<input name="rate" type="number" min="0" max="100" step="0.01" required defaultValue={v?.rate} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Used for
        <select name="used_for" defaultValue={v?.used_for ?? 'salon_service'} className="ui-chip">
          <option value="salon_service">Salon service</option>
          <option value="platform_fee">Platform fee</option>
        </select>
      </label>
      <label className="grid gap-1 text-sm">Input tax credit
        <select name="itc" defaultValue={v?.itc_allowed ? 'yes' : 'no'} className="ui-chip">
          <option value="no">No</option>
          <option value="yes">Yes</option>
        </select>
      </label>
    </>
  );
}

/** The heading's button and the drawer it opens. */
export function AddGstCode() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={styles.add} onClick={() => setOpen(true)}><span aria-hidden="true">+</span> Add GST code</button>
      <Drawer open={open} title="Add a GST code" onClose={() => setOpen(false)}>
        <CreateForm />
      </Drawer>
    </>
  );
}

function CreateForm() {
  const {result, submit, pending, save} = useResult(createGstCode);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => { if (result.ok) form.current?.reset(); }, [result]);
  return (
    <form ref={form} action={submit} onSubmit={save} aria-label="Add GST code" className="grid gap-3">
      <Fields />
      <p className="text-sm ui-muted">Saved as configuration only. Nothing is charged.</p>
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Create GST code'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

function EditForm({code}: {code: GstCode}) {
  const {result, submit, pending, save} = useResult(editGstCode.bind(null, code.id));
  return (
    <form action={submit} onSubmit={save} aria-label={`Edit ${code.values.code}`} className="grid gap-3">
      <Fields code={code} />
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

function RestoreButton({id, number}: {id: string; number: string}) {
  const [result, submit, pending] = useActionState((previous: ActionResult) => setGstCodeActive(id, true, previous), initial);
  return (
    <form action={submit} aria-label={`Restore ${number}`} className="grid justify-items-start gap-1">
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Working…' : 'Restore'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
