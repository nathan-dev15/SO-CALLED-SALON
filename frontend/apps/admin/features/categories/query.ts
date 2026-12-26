import type {ListConfig} from '../list/query';

export const CATEGORIES: ListConfig = {
  base: '/dashboard/categories',
  noun: ['category', 'categories'],
  searchLabel: 'Search categories',
  placeholder: 'Search name or description',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', allowed: ['active', 'retired'], text: (v) => (v === 'active' ? 'Active' : 'Retired')},
    {key: 'usage', label: 'Services', any: 'Any', allowed: ['used', 'unused'], text: (v) => (v === 'used' ? 'Has services' : 'No services')},
  ],
  sorts: {name: 'Name', status: 'Status', services: 'Services', recent: 'Recently added'},
  defaultSort: 'name',
};
