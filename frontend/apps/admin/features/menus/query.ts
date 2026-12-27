import type {ListConfig} from '../list/query';

export const PORTALS: Record<string, string> = {customer: 'Customer', salon: 'Salon', stylist: 'Stylist', admin: 'Super admin'};
export const STATES: Record<string, string> = {active: 'Shown', hidden: 'Hidden'};

export const MENUS: ListConfig = {
  base: '/dashboard/menus',
  noun: ['menu entry', 'menu entries'],
  searchLabel: 'Search menu entries',
  placeholder: 'Search label or route',
  filters: [
    {key: 'portal', label: 'Portal', any: 'All portals', allowed: Object.keys(PORTALS), text: (v) => PORTALS[v] ?? v},
    {key: 'status', label: 'Status', any: 'All statuses', allowed: Object.keys(STATES), text: (v) => STATES[v] ?? v},
  ],
  sorts: {order: 'Menu order', label: 'Label', portal: 'Portal', route: 'Route'},
  defaultSort: 'order',
};
