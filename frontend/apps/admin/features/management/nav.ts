import type {NavGroup} from '../../components/admin-shell';
import {moduleFor, navGroups} from './config';

const PREFIX = '/dashboard';
export const pathFor = (slug: string) => (slug === 'dashboard' ? PREFIX : `${PREFIX}/${slug}`);

/** The side menu: the screens this admin's permissions allow. */
export function navFor(role: string, permissions: readonly string[]): NavGroup[] {
  return navGroups
    .map((group) => ({
      label: group.label,
      items: group.slugs.flatMap((slug) => {
        const mod = moduleFor(role, slug);
        return mod && permissions.includes(mod.permission) ? [{href: pathFor(slug), label: mod.label, slug}] : [];
      }),
    }))
    .filter((group) => group.items.length > 0);
}
