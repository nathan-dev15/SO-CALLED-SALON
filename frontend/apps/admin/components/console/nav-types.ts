/** The side menu's shape. `features/management/nav.ts` builds it from the admin's permissions. */
export type NavItem = {href: string; label: string; slug: string};
export type NavGroup = {label: string; items: NavItem[]};
