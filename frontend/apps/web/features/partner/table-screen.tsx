import type {ReactNode} from 'react';
import {DataTable, EmptyState, type Column, type RecordRow} from '@salon/ui';
import {mutate} from '../management/actions';
import type {Field} from '@salon/ui';
import {EditDrawer} from './edit-drawer';
import {Pager} from './pager';

export type Descriptor = {
  slug: string;
  lead: string;
  fields: readonly Field[];
  columns: readonly Column[];
  addLabel?: string;
  editTitle?: string;
  empty: {title: string; body: string};
  /** A screen that needs more than an Edit button draws its own actions cell. */
  actions?: (row: RecordRow, canWrite: boolean) => ReactNode;
};

/** The Add button for a screen's heading, or nothing without write permission. */
export function addAction(desc: Descriptor, canWrite: boolean) {
  if (!canWrite || !desc.addLabel || desc.fields.length === 0) return undefined;
  return <EditDrawer buttonLabel={desc.addLabel} title={desc.addLabel} fields={[...desc.fields]} action={mutate.bind(null, 'TENANT_ADMIN', desc.slug, undefined)} />;
}

/** The table for a redesigned owner list: the descriptor's columns, an Edit panel per row when allowed, then the pager. */
export function TableScreen({desc, rows, canWrite, page, nextHref, prevHref}: {desc: Descriptor; rows: RecordRow[]; canWrite: boolean; page: number; nextHref?: string; prevHref?: string}) {
  const editRender = (row: RecordRow) => (canWrite && desc.editTitle ? <EditDrawer buttonLabel="Edit" title={desc.editTitle} fields={[...desc.fields]} action={mutate.bind(null, 'TENANT_ADMIN', desc.slug, row.id)} row={row} /> : null);
  const render = desc.actions ? (row: RecordRow) => desc.actions!(row, canWrite) : editRender;
  const hasActionColumn = canWrite && (Boolean(desc.actions) || Boolean(desc.editTitle));
  const columns: Column[] = hasActionColumn ? [...desc.columns, {key: 'actions', label: '', align: 'right', render}] : [...desc.columns];
  return (
    <section className="ui-card">
      <DataTable columns={columns} rows={rows} empty={<EmptyState title={desc.empty.title} body={desc.empty.body} />} caption={desc.slug} />
      <Pager page={page} hasNext={Boolean(nextHref)} prevHref={prevHref} nextHref={nextHref} />
    </section>
  );
}
