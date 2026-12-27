'use client';
import {useState} from 'react';
import {Drawer, RecordEditor, type Field, type Mutation, type RecordRow} from '@salon/ui';
import {DeleteAccountPanel} from '../../account/delete-account-panel';

/** The salon's own details: one card, an Edit panel, and the close-account panel below. */
export function SalonProfileView({row, fields, action, canWrite}: {row: RecordRow | undefined; fields: Field[]; action: Mutation; canWrite: boolean}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="grid gap-6">
      <section className="ui-card grid gap-3">
        {row ? (
          <dl className="grid gap-2">
            {fields.map((f) => (
              <div key={f.name} className="flex flex-wrap justify-between gap-2 border-b border-[color:var(--line)] pb-2 last:border-0">
                <dt className="ui-muted">{(f.label ?? f.name).replace(/_/g, ' ')}</dt>
                <dd className="font-medium">{String(row.values[f.name] ?? '—')}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>No salon profile yet.</p>
        )}
        {canWrite && row && (
          <>
            <button type="button" className="ui-btn ui-btn-outline w-fit" onClick={() => setOpen(true)}>Edit salon profile</button>
            <Drawer open={open} title="Edit salon profile" onClose={() => setOpen(false)}>
              <RecordEditor heading="Edit salon profile" fields={fields} action={action} row={row} onSaved={() => setOpen(false)} />
            </Drawer>
          </>
        )}
      </section>
      <DeleteAccountPanel kind="TENANT_ADMIN" />
    </div>
  );
}
