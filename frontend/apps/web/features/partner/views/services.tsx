import {money, type Column} from '@salon/ui';
import {modules} from '../../management/config';
import type {Descriptor} from '../table-screen';

const columns: Column[] = [
  {key: 'name', label: 'Service'},
  {key: 'price', label: 'Price', align: 'right', render: (row) => money(Number(row.values.price))},
  {key: 'duration_minutes', label: 'Duration', align: 'right', render: (row) => `${row.values.duration_minutes} min`},
  {key: 'category', label: 'Category'},
];

export const servicesScreen: Descriptor = {
  slug: 'services',
  lead: 'The treatments your salon offers.',
  fields: modules.TENANT_ADMIN.services.fields,
  columns,
  addLabel: 'Add service',
  editTitle: 'Edit service',
  empty: {title: 'No services yet', body: 'Add the treatments your salon offers so customers can book them.'},
};
