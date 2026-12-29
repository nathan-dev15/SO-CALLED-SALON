import type {ListConfig} from '../list/query';

/** An active `salon_service` GST code a category may point at, as the add/edit form offers it. */
export type GstOption = {id: string; code: string; name: string};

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
