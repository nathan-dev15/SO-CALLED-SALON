import type {ListConfig} from '../list/query';

export const STYLISTS: ListConfig = {
  base: '/dashboard/stylists',
  noun: ['stylist', 'stylists'],
  searchLabel: 'Search stylists',
  placeholder: 'Search stylist or salon',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', allowed: ['active', 'inactive'], text: (v) => (v === 'active' ? 'Active' : 'Inactive')},
    {key: 'salon', label: 'Salon', any: 'All salons', searchable: true, text: (v) => v},
  ],
  sorts: {recent: 'Recently added', name: 'Name', salon: 'Salon', branches: 'Branches', status: 'Status'},
  defaultSort: 'recent',
};
