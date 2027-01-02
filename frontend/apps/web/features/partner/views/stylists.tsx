import {StatusBadge, type Column, type Tone} from '@salon/ui';
import {StylistActions} from '../../management/stylist-actions';
import {modules} from '../../management/config';
import type {BranchOption} from '../stylists/options';
import {EditStylist} from '../stylists/stylist-form';
import type {Descriptor} from '../table-screen';

const badge: Record<string, {label: string; tone: Tone}> = {
  invited: {label: 'Invited', tone: 'warn'},
  active: {label: 'Active', tone: 'ok'},
  disabled: {label: 'Deactivated', tone: 'muted'},
};

const columns: Column[] = [
  {key: 'name', label: 'Stylist'},
  {key: 'email', label: 'Email'},
  {key: 'branch', label: 'Branch', render: (row) => String(row.values.branch ?? '') || '—'},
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
export function stylistsScreen(branches: BranchOption[], locked: string | undefined, filtered: boolean): Descriptor {
  return {
    slug: 'stylists',
    lead: 'The people who take appointments at your salon.',
    fields: modules.TENANT_ADMIN.stylists.fields,
    columns,
    editTitle: 'Edit stylist',
    empty: filtered
      ? {title: 'No stylists at this branch', body: 'Choose another branch, or reset the filter.'}
      : {title: 'No stylists yet', body: 'Invite a stylist so they can take appointments.'},
    // The actions column (Edit, resend, deactivate) only appears with write permission.
    actions: (row, canWrite) => (
      canWrite ? <div className="grid justify-items-end gap-2">
        <EditStylist branches={branches} locked={locked} row={row} />
        <StylistActions id={row.id} name={String(row.values.name)} status={row.values.status} />
      </div> : null
    ),
  };
}
