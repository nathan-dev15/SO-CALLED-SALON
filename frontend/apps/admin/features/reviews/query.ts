import type {ListConfig} from '../list/query';

export const STATUS_LABELS: Record<string, string> = {visible: 'Visible', hidden: 'Hidden'};

export const REVIEWS: ListConfig = {
  base: '/dashboard/reviews',
  noun: ['review', 'reviews'],
  searchLabel: 'Search reviews',
  placeholder: 'Search review, customer or salon',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', allowed: Object.keys(STATUS_LABELS), text: (v) => STATUS_LABELS[v] ?? v},
    {key: 'rating', label: 'Rating', any: 'Any rating', allowed: ['5', '4', '3', '2', '1'], text: (v) => (v === '1' ? '1 star' : `${v} stars`)},
    {key: 'salon', label: 'Salon', any: 'All salons', searchable: true, text: (v) => v},
  ],
  sorts: {recent: 'Newest', rating: 'Rating', salon: 'Salon', customer: 'Customer', status: 'Status'},
  defaultSort: 'recent',
};
