// Known serious or critical axe-core violations, by screen: UI defects recorded when the check
// was added, not yet fixed. Remove an entry once its defect is fixed; do not add entries to hide new ones.

// document-title: these screens have no <title>.
const untitled = [
  'home', 'salon', 'stylist', 'login', 'register', 'owner-login', 'stylist-login', 'admin-sign-in',
  'account', 'account-appointments', 'account-profile', 'book',
  'owner-salon', 'owner-branches', 'owner-categories', 'owner-services', 'owner-stylists', 'owner-working-hours', 'owner-holidays',
  'stylist-availability', 'stylist-profile',
  'admin-overview', 'admin-tenants', 'admin-users', 'admin-plans', 'admin-subscriptions', 'admin-categories', 'admin-audit', 'admin-reports', 'admin-settings',
];

export const accessibilityBaseline: Record<string, string[]> = Object.fromEntries(untitled.map((screen) => [screen, ['document-title']]));
