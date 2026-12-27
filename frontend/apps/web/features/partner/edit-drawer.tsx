'use client';
import {useState} from 'react';
import {Drawer, RecordEditor, type Field, type Mutation, type RecordRow} from '@salon/ui';

/** A button that opens a side panel holding the add or edit form. The panel closes when the save succeeds. */
export function EditDrawer({buttonLabel, title, fields, action, row}: {buttonLabel: string; title: string; fields: Field[]; action: Mutation; row?: RecordRow}) {
  const [open, setOpen] = useState(false);
  const className = row ? 'ui-btn ui-btn-outline' : 'ui-btn ui-btn-primary';
  return (
    <>
      <button type="button" className={className} onClick={() => setOpen(true)}>{buttonLabel}</button>
      <Drawer open={open} title={title} onClose={() => setOpen(false)}>
        <RecordEditor heading={title} fields={fields} action={action} row={row} onSaved={() => setOpen(false)} />
      </Drawer>
    </>
  );
}
