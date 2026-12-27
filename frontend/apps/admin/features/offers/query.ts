import {money} from '@salon/ui';
import type {ListConfig} from '../list/query';

export const STATUS_LABELS: Record<string, string> = {draft: 'Draft', active: 'Active', paused: 'Paused'};
export const DISCOUNT_LABELS: Record<string, string> = {percent: 'Percentage off', amount: 'Amount off (₹)', fixed_price: 'Fixed price (₹)'};

/** "100% off", "₹10 off" or, for a fixed price, what `fixed` says about the amount. */
export function discountText(type: string, value: string, fixed: (price: string) => string): string {
  const amount = Number(value);
  if (type === 'percent') return `${amount}% off`;
  return type === 'amount' ? `${money(amount)} off` : fixed(money(amount));
}

export const OFFERS: ListConfig = {
  base: '/dashboard/offers',
  noun: ['offer', 'offers'],
  searchLabel: 'Search offers',
  placeholder: 'Search name or eligibility',
  filters: [{key: 'status', label: 'Status', any: 'All statuses', allowed: Object.keys(STATUS_LABELS), text: (v) => STATUS_LABELS[v] ?? v}],
  sorts: {recent: 'Recently added', name: 'Name', eligibility: 'Eligibility', benefit: 'Benefit', status: 'Status'},
  defaultSort: 'recent',
};
