import type {ListConfig} from '../list/query';

export const ROLE_LABELS: Record<string, string> = {CUSTOMER: 'Customer', TENANT_ADMIN: 'Salon owner', STYLIST: 'Stylist', SUPER_ADMIN: 'Super admin'};
export const USER_STATUS_LABELS: Record<string, string> = {active: 'Active', invited: 'Invited', disabled: 'Disabled', anonymised: 'Anonymised'};

export const USERS: ListConfig = {
  base: '/dashboard/users',
  noun: ['account', 'accounts'],
  searchLabel: 'Search users',
  placeholder: 'Search name or email',
  filters: [
    {key: 'role', label: 'Role', any: 'All roles', allowed: Object.keys(ROLE_LABELS), text: (v) => ROLE_LABELS[v] ?? v},
    {key: 'status', label: 'Status', any: 'All statuses', allowed: Object.keys(USER_STATUS_LABELS), text: (v) => USER_STATUS_LABELS[v] ?? v},
  ],
  sorts: {recent: 'Recently joined', name: 'Name', email: 'Email', role: 'Role', status: 'Status'},
  defaultSort: 'recent',
};
