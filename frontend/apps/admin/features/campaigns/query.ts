import type {ListConfig} from '../list/query';

export const KINDS = ['referral', 'sponsored', 'package'] as const;
export type Kind = (typeof KINDS)[number];
export const KIND_LABELS: Record<string, string> = {referral: 'Referral policy', sponsored: 'Sponsored listing', package: 'Service package'};

export const CAMPAIGNS: ListConfig = {
  base: '/dashboard/campaigns',
  noun: ['draft', 'drafts'],
  searchLabel: 'Search drafts',
  placeholder: 'Search by draft name',
  filters: [{key: 'kind', label: 'Type', any: 'All types', allowed: KINDS, text: (v) => KIND_LABELS[v] ?? v}],
  sorts: {recent: 'Recently changed', name: 'Draft', kind: 'Type'},
  defaultSort: 'recent',
};
