import type {Column} from '@salon/ui';
import {modules} from '../../management/config';
import type {Descriptor} from '../table-screen';

const columns: Column[] = [
  {key: 'name', label: 'Branch'},
  {key: 'address', label: 'Address'},
  {key: 'phone', label: 'Phone'},
];

export const branchesScreen: Descriptor = {
  slug: 'branches',
  lead: "Your salon's locations.",
  fields: modules.TENANT_ADMIN.branches.fields,
  columns,
  addLabel: 'Add branch',
  editTitle: 'Edit branch',
  empty: {title: 'No branches yet', body: 'Add a branch so customers know where to find you.'},
};
