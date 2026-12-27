import {istDate, type Column} from '@salon/ui';
import {modules} from '../../management/config';
import type {Descriptor} from '../table-screen';

const columns: Column[] = [
  {key: 'name', label: 'Holiday'},
  {key: 'date', label: 'Date', render: (row) => istDate(`${String(row.values.date)}T00:00:00Z`)},
];

export const holidaysScreen: Descriptor = {
  slug: 'holidays',
  lead: 'Days your salon is closed.',
  fields: modules.TENANT_ADMIN.holidays.fields,
  columns,
  addLabel: 'Add holiday',
  editTitle: 'Edit holiday',
  empty: {title: 'No holidays yet', body: 'Add a holiday so customers cannot book on days you are closed.'},
};
