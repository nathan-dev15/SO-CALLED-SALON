import type {NavGroup} from '@salon/ui/console/nav-types';
import {moduleFor} from '../management/config';

const GROUPS: [label: string, slugs: string[]][] = [
  ['Home', ['dashboard']],
  ['Bookings', ['appointments', 'calendar']],
  ['Salon', ['salon', 'branches', 'categories', 'services']],
  ['Team', ['stylists', 'working-hours', 'availability', 'holidays']],
  ['Business', ['customers', 'subscriptions']],
  ['Marketing', ['offers']],
];

/** The owner's side menu: every released screen the session may read, under its group. */
export function ownerNav(permissions: readonly string[], branch = false): NavGroup[] {
  return GROUPS.map(([label, slugs]) => ({
    label,
    items: slugs.flatMap((slug) => {
      const mod = moduleFor('TENANT_ADMIN', slug);
      return mod && permissions.includes(mod.permission) ? [{href: `/partner/${slug}`, label: branch && slug === 'branches' ? 'My branch' : mod.label, slug}] : [];
    }),
  })).filter((group) => group.items.length > 0);
}
