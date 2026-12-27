import type {ListConfig} from '../list/query';

export const STATUS_LABELS: Record<string, string> = {draft: 'Draft', active: 'Active', paused: 'Paused', blocked: 'Blocked'};
export const VALIDITY_LABELS: Record<string, string> = {running: 'Running', upcoming: 'Upcoming', expired: 'Expired'};

export const SALON_OFFERS: ListConfig = {
  base: '/dashboard/salon-offers',
  noun: ['salon offer', 'salon offers'],
  searchLabel: 'Search salon offers',
  placeholder: 'Search offer or salon',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', allowed: Object.keys(STATUS_LABELS), text: (v) => STATUS_LABELS[v] ?? v},
    {key: 'salon', label: 'Salon', any: 'All salons', searchable: true, text: (v) => v},
    {key: 'validity', label: 'Validity', any: 'Any time', allowed: Object.keys(VALIDITY_LABELS), text: (v) => VALIDITY_LABELS[v] ?? v},
  ],
  sorts: {recent: 'Recently added', name: 'Offer', salon: 'Salon', price: 'Offer price', validity: 'End date', status: 'Status'},
  defaultSort: 'recent',
};
