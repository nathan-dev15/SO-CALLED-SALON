'use client';
import {useState} from 'react';
import {Drawer, RecordEditor, type Field, type Mutation, type RecordRow} from '@salon/ui';

/**
 * One row's editor behind a button, in a `Drawer` — so a list of twenty records is twenty buttons, not twenty
 * stacked forms (the old `page.tsx` behaviour, UX plan G18). The save uses the same server action the table
 * passes down; the drawer stays open on the reply so the operator sees "Saved." before closing it.
 */
export function EditRowDrawer({title, fields, row, action, label = 'Edit'}: {title: string; fields: Field[]; row: RecordRow; action: Mutation; label?: string}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="ui-btn ui-btn-outline" onClick={() => setOpen(true)}>{label}</button>
      <Drawer open={open} title={title} onClose={() => setOpen(false)}>
        <RecordEditor fields={fields} row={row} action={action} />
      </Drawer>
    </>
  );
}
