import {listSearch, parseList, type ListConfig, type ListQuery, type RawSearchParams} from '../list/query';

export const SALON_BASE = '/dashboard/tenants';
export const NEW_SALON = `${SALON_BASE}/new`;

export const STATUS_LABELS: Record<string, string> = {approved: 'Active', pending: 'Pending', suspended: 'Suspended', rejected: 'Rejected', closed: 'Closed'};

export const TENANTS: ListConfig = {
  base: SALON_BASE,
  noun: ['tenant', 'tenants'],
  searchLabel: 'Search tenants',
  placeholder: 'Search shop, owner email or tenant ID',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', multi: true, allowed: Object.keys(STATUS_LABELS), text: (v) => STATUS_LABELS[v] ?? v},
    {key: 'city', label: 'City', any: 'All cities', multi: true, searchable: true, text: (v) => v},
    // An empty plan means the salon has none.
    {key: 'plan', label: 'Plan', any: 'Any plan', text: (v) => v || 'No plan'},
    {key: 'invite', label: 'Owner invite', any: 'Any', allowed: ['accepted', 'pending'], text: (v) => (v === 'accepted' ? 'Accepted' : 'Not yet accepted')},
    {key: 'pin', label: 'PIN code', any: 'Any', allowed: ['added', 'pending'], text: (v) => (v === 'added' ? 'PIN added' : 'PIN pending')},
  ],
  sorts: {recent: 'Recently added', name: 'Shop name', email: 'Owner email', plan: 'Plan', status: 'Status', id: 'Tenant ID'},
  defaultSort: 'recent',
};

export const parseQuery = (raw: RawSearchParams) => parseList(TENANTS, raw);
export const toSearch = (query: ListQuery) => listSearch(TENANTS, query);
