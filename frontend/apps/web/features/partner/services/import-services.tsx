'use client';
import {useRef, useState, useTransition} from 'react';
import {unstable_rethrow} from 'next/navigation';
import {Drawer, money} from '@salon/ui';
import list from '@salon/ui/list.module.css';
import {commitImport, previewImport, type ImportResult, type PreviewResult} from './actions';
import {groupName, type ImportCheck} from './model';
import styles from './services.module.css';

/** Runs one upload at a time; a second press in the same tick is ignored before the button disables. */
function useGuarded() {
  const [pending, start] = useTransition();
  const running = useRef(false);
  function run<T>(send: () => Promise<T>, done: (result: T) => void) {
    if (running.current) return;
    running.current = true;
    start(async () => {
      let result: T | undefined;
      let ok = false;
      try {
        result = await send();
        ok = true;
      } catch (error) {
        unstable_rethrow(error); // Next.js's own "not found" and "redirect"
      } finally {
        running.current = false;
      }
      if (ok) start(() => done(result as T));
    });
  }
  return {pending, run};
}

/** "Import from Excel": a drawer that previews an uploaded sheet, then adds it all at once. */
export function ImportServices() {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState('');
  const [check, setCheck] = useState<ImportCheck | null>(null);
  const [problem, setProblem] = useState('');
  const {pending, run} = useGuarded();
  const fileRef = useRef<HTMLInputElement>(null);

  const reset = () => {
    setCheck(null);
    setProblem('');
    if (fileRef.current) fileRef.current.value = '';
  };
  const close = () => {
    setOpen(false);
    reset();
  };

  const formData = () => {
    const file = fileRef.current?.files?.[0];
    if (!file) return null;
    const form = new FormData();
    form.append('file', file);
    return form;
  };

  const preview = () => {
    const form = formData();
    setCheck(null);
    setProblem('');
    if (!form) return;
    run<PreviewResult>(() => previewImport(form), (r) => (r.ok ? setCheck(r.check) : setProblem(r.message)));
  };

  const add = () => {
    const form = formData();
    if (!form) return;
    run<ImportResult>(() => commitImport(form), (r) => {
      if (r.ok) {
        setMessage(r.message);
        close();
      } else {
        setProblem(r.message);
      }
    });
  };

  const ready = check && check.invalid === 0 && check.valid > 0;
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => setOpen(true)}>Import from Excel</button>
      <p role="status" className="ui-sr-only">{message}</p>
      <Drawer open={open} title="Import services from Excel" onClose={close}>
        <div className={styles.import}>
          <p>Download the template, fill in one service per row, then upload it. New services are added; services you already have are not changed.</p>
          <label className={styles.file}>
            <span>Excel file (.xlsx)</span>
            <input ref={fileRef} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              disabled={pending} onChange={preview} />
          </label>
          {pending && !check && <p>Checking the file…</p>}
          <p role="alert" className={styles.refused}>{problem}</p>
          {check && <Review check={check} />}
          {ready && (
            <button type="button" className="ui-btn ui-btn-primary" disabled={pending} onClick={add}>
              {pending ? 'Adding…' : `Add ${check.valid} service${check.valid === 1 ? '' : 's'}`}
            </button>
          )}
          {check && check.invalid > 0 && (
            <p className={styles.nobody}>Fix the rows listed above, save the file and upload it again. Nothing has been added.</p>
          )}
        </div>
      </Drawer>
    </>
  );
}

function Review({check}: {check: ImportCheck}) {
  return (
    <section aria-label="What the file contains" className={styles.review}>
      <p>{check.total} row{check.total === 1 ? '' : 's'}: {check.valid} to add, {check.invalid} with problems.</p>
      {check.problems.length > 0 && (
        <table className={list.table}>
          <thead><tr><th>Row</th><th>Problem</th></tr></thead>
          <tbody>{check.problems.map((p) => (
            <tr key={p.row}><td data-label="Row">{p.row}</td><td data-label="Problem">{p.messages.join(' ')}</td></tr>
          ))}</tbody>
        </table>
      )}
      {check.adding.length > 0 && (
        <table className={list.table}>
          <thead><tr><th>Row</th><th>Service</th><th>Category</th><th>Price</th><th>Duration</th><th>Customer group</th><th>Stylists</th></tr></thead>
          <tbody>{check.adding.map((r) => (
            <tr key={r.row}>
              <td data-label="Row">{r.row}</td>
              <td data-label="Service">{r.name}</td>
              <td data-label="Category">{r.category}</td>
              <td data-label="Price">{money(r.price)}</td>
              <td data-label="Duration">{r.duration_minutes} min</td>
              <td data-label="Customer group">{groupName(r.customer_group)}</td>
              <td data-label="Stylists">{r.stylists || 'All stylists'}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </section>
  );
}
