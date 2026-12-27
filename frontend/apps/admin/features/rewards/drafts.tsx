'use client';
import {useState} from 'react';
import {ConfirmAction, Drawer, type ActionResult, type RecordRow} from '@salon/ui';
import {VersionForm, type NumberField} from './version-form';
import styles from './versions.module.css';

type One = (id: string, previous: ActionResult) => Promise<ActionResult>;
export type VersionActions = {
  save: (id: string | undefined, previous: ActionResult, form: FormData) => Promise<ActionResult>;
  activate: One;
  remove: One;
};
export type Draft = {row: RecordRow; summary: string};

/** The saved drafts. Only a draft can be edited, activated or deleted. */
export function Drafts({title, replaces, drafts, fields, actions, canWrite}: {
  title: string;
  /** What activating takes the place of: "policy" or "plan". */
  replaces: string;
  drafts: Draft[];
  fields: readonly NumberField[];
  actions: VersionActions;
  canWrite: boolean;
}) {
  // Kept here because an activated or deleted draft leaves the list, its own message with it.
  const [notice, setNotice] = useState('');
  const run = (action: One, id: string) => async (previous: ActionResult) => {
    const result = await action(id, previous);
    if (result.ok) setNotice(result.message);
    return result;
  };
  return (
    <section className={styles.card} aria-label={title}>
      <h2>{title}</h2>
      <p role="status">{notice}</p>
      {drafts.length === 0 ? (
        <p className={styles.muted}>No drafts.</p>
      ) : (
        <ul className={styles.drafts}>
          {drafts.map(({row, summary}, index) => {
            const name = `draft ${index + 1}`;
            return (
              <li key={row.id}>
                <p>{summary}</p>
                {canWrite && (
                  <div className={styles.rowActions}>
                    <EditDraft row={row} name={name} fields={fields} save={actions.save} />
                    <ConfirmAction
                      label="Activate"
                      question={`Activate this draft? It replaces the active ${replaces}.`}
                      confirmLabel="Activate draft"
                      formLabel={`Activate ${name}`}
                      variant="primary"
                      action={run(actions.activate, row.id)}
                    />
                    <ConfirmAction
                      label="Delete"
                      question="Delete this draft?"
                      confirmLabel="Delete draft"
                      formLabel={`Delete ${name}`}
                      action={run(actions.remove, row.id)}
                    />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function EditDraft({row, name, fields, save}: {row: RecordRow; name: string; fields: readonly NumberField[]; save: VersionActions['save']}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" aria-label={`Edit ${name}`} onClick={() => setOpen(true)}>Edit</button>
      <Drawer className="ui-modal" open={open} title={`Edit ${name}`} onClose={() => setOpen(false)}>
        <VersionForm label={`Edit ${name}`} fields={fields} values={row.values} save={save.bind(null, row.id)} submitLabel="Save" onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}
