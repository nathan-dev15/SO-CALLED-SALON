import {StatusBadge, type Column, type Tone} from '@salon/ui';
import {StylistActions} from '../../management/stylist-actions';
import {mutate} from '../../management/actions';
import {modules} from '../../management/config';
import {EditDrawer} from '../edit-drawer';
import type {Descriptor} from '../table-screen';

const badge: Record<string, {label: string; tone: Tone}> = {
  invited: {label: 'Invited', tone: 'warn'},
  active: {label: 'Active', tone: 'ok'},
  disabled: {label: 'Deactivated', tone: 'muted'},
};

export const STATUSES = [
  {key: '', label: 'All'},
  {key: 'active', label: 'Active'},
  {key: 'invited', label: 'Invited'},
  {key: 'disabled', label: 'Deactivated'},
] as const;

const columns: Column[] = [
  {key: 'name', label: 'Stylist'},
  {key: 'email', label: 'Email'},
  {
    key: 'status',
    label: 'Status',
    render: (row) => {
      const seen = badge[String(row.values.status)];
      return seen ? <StatusBadge label={seen.label} tone={seen.tone} /> : null;
    },
  },
];

/** The stylists screen: a table with an Edit panel, resend and deactivate on each row. */
export const stylistsScreen: Descriptor = {
  slug: 'stylists',
  lead: 'The people who take appointments at your salon.',
  fields: modules.TENANT_ADMIN.stylists.fields,
  columns,
  addLabel: 'Add stylist',
  editTitle: 'Edit stylist',
  empty: {title: 'No stylists yet', body: 'Invite a stylist so they can take appointments.'},
  // The redesigned actions column (Edit, resend, deactivate) only appears with write permission.
  actions: (row, canWrite) => (
    canWrite ? <div className="grid justify-items-end gap-2">
      <EditDrawer buttonLabel="Edit" title="Edit stylist" fields={[...modules.TENANT_ADMIN.stylists.fields]} action={mutate.bind(null, 'TENANT_ADMIN', 'stylists', row.id)} row={row} />
      <StylistActions id={row.id} name={String(row.values.name)} status={row.values.status} />
    </div> : null
  ),
};
