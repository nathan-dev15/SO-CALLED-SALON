import {termLabel, type Column} from '@salon/ui';
import {modules} from '../../management/config';
import type {Descriptor} from '../table-screen';

const columns: Column[] = [
  {key: 'day', label: 'Day'},
  {key: 'start', label: 'Opens'},
  {key: 'end', label: 'Closes'},
];
void termLabel;

export const workingHoursScreen: Descriptor = {
  slug: 'working-hours',
  lead: 'When your salon is open each day.',
  fields: modules.TENANT_ADMIN['working-hours'].fields,
  columns,
  addLabel: 'Add hours',
  editTitle: 'Edit hours',
  empty: {title: 'No working hours yet', body: 'Add the hours your salon is open so customers can book.'},
};
