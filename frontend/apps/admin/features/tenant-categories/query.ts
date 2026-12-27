import type {ListConfig} from '../list/query';

export const STATES: Record<string, string> = {active: 'Active', inactive: 'Inactive'};

export const TENANT_CATEGORIES: ListConfig = {
  base: '/dashboard/tenant-categories',
  noun: ['category', 'categories'],
  searchLabel: 'Search categories',
  placeholder: 'Search categories',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', allowed: Object.keys(STATES), text: (v) => STATES[v] ?? v},
  ],
  sorts: {order: 'Order', name: 'Category', tenants: 'Tenants', status: 'Status'},
  defaultSort: 'order',
};
