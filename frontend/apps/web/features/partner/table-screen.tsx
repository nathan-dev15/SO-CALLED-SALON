import Link from 'next/link';
import type {ReactNode} from 'react';
import {DataTable, EmptyState, type Column, type RecordRow} from '@salon/ui';
import {mutate} from '../management/actions';
import type {Field} from '@salon/ui';
import {EditDrawer} from './edit-drawer';

export type Descriptor = {
  slug: string;
  lead: string;
  fields: readonly Field[];
  columns: readonly Column[];
  addLabel: string;
  editTitle: string;
  empty: {title: string; body: string};
  /** A screen that needs more than an Edit button draws its own actions cell. */
  actions?: (row: RecordRow) => ReactNode;
};

/** The Add button for a screen's heading, or nothing without write permission. */
export function addAction(desc: Descriptor, canWrite: boolean) {
  if (!canWrite) return undefined;
  return <EditDrawer buttonLabel={desc.addLabel} title={desc.addLabel} fields={[...desc.fields]} action={mutate.bind(null, 'TENANT_ADMIN', desc.slug, undefined)} />;
}

/** The table for a redesigned owner list: the descriptor's columns, an Edit panel per row when allowed, then the pager. */
export function TableScreen({desc, rows, canWrite, nextHref}: {desc: Descriptor; rows: RecordRow[]; canWrite: boolean; nextHref?: string}) {
  const render = desc.actions ?? ((row: RecordRow) => <EditDrawer buttonLabel="Edit" title={desc.editTitle} fields={[...desc.fields]} action={mutate.bind(null, 'TENANT_ADMIN', desc.slug, row.id)} row={row} />);
  const columns: Column[] = canWrite ? [...desc.columns, {key: 'actions', label: '', align: 'right', render}] : [...desc.columns];
  return (
    <>
      <DataTable columns={columns} rows={rows} empty={<EmptyState title={desc.empty.title} body={desc.empty.body} />} caption={desc.slug} />
      {nextHref && <Link className="ui-btn ui-btn-outline w-fit" href={nextHref}>Next page</Link>}
    </>
  );
}
