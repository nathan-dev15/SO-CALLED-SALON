import {modules, moduleFor} from './config';

/** The address of a management screen. The super admin app serves its screens under /dashboard. */
export function screenPath(role: string, slug: string) {
  const prefix = role === 'SUPER_ADMIN' ? '/dashboard' : role === 'TENANT_ADMIN' ? '/partner' : '/stylist';
  return role === 'SUPER_ADMIN' && slug === 'dashboard' ? prefix : `${prefix}/${slug}`;
}

/** The menu: every released screen the session may read. */
export function navItems(role: string, permissions: readonly string[]) {
  const group = modules[role as keyof typeof modules];
  return Object.keys(group).flatMap((slug) => {
    const item = moduleFor(role, slug);
    return item && permissions.includes(item.permission) ? [{href: screenPath(role, slug), label: item.label}] : [];
  });
}

export const shellTitle = (role: string) => (role === 'SUPER_ADMIN' ? 'Administration' : role === 'TENANT_ADMIN' ? 'Salon owner' : 'Stylist');
