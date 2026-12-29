export const modules = {
  "SUPER_ADMIN": {
    "dashboard": {
      "label": "Overview",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_DASHBOARD_PATH",
      "permission": "super_admin.dashboard.read",
      "writePermission": "super_admin.dashboard.write"
    },
    "tenants": {
      "label": "Manage tenants",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_TENANTS_PATH",
      "permission": "super_admin.tenants.read",
      "writePermission": "super_admin.tenants.write"
    },
    "users": {
      "label": "Users",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_USERS_PATH",
      "permission": "super_admin.users.read",
      "writePermission": "super_admin.users.write"
    },
    "plans": {
      "label": "Subscription plans",
      "fields": [
        {
          "name": "name",
          "type": "text"
        },
        {
          "name": "price",
          "type": "number"
        },
        {
          "name": "billing_interval",
          "type": "text",
          "options": ["monthly", "quarterly", "half_yearly", "yearly"],
          "defaultValue": "monthly"
        }
      ],
      "editable": true,
      "endpoint": "SUPER_ADMIN_PLANS_PATH",
      "permission": "super_admin.plans.read",
      "writePermission": "super_admin.plans.write"
    },
    "subscriptions": {
      "label": "Subscriptions",
      "fields": [
        {
          "name": "tenant_id",
          "type": "uuid"
        },
        {
          "name": "plan_id",
          "type": "uuid"
        }
      ],
      "editable": true,
      "edit": false,
      "endpoint": "SUPER_ADMIN_SUBSCRIPTIONS_PATH",
      "permission": "super_admin.subscriptions.read",
      "writePermission": "super_admin.subscriptions.write"
    },
    "categories": {
      "label": "Service categories",
      "fields": [
        {
          "name": "name",
          "type": "text"
        },
        {
          "name": "description",
          "type": "text"
        }
      ],
      "editable": true,
      "endpoint": "SUPER_ADMIN_CATEGORIES_PATH",
      "permission": "super_admin.categories.read",
      "writePermission": "super_admin.categories.write"
    },
    "audit": {
      "label": "Audit logs",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_AUDIT_PATH",
      "permission": "super_admin.audit.read",
      "writePermission": "super_admin.audit.write"
    },
    "reports": {
      "label": "Reports & insights",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_REPORTS_PATH",
      "permission": "super_admin.reports.read",
      "writePermission": "super_admin.reports.write"
    },
    "settings": {
      "label": "System configuration",
      "fields": [
        {
          "name": "booking_hold_minutes",
          "type": "number"
        },
        {
          "name": "max_sessions",
          "type": "number"
        }
      ],
      "editable": true,
      "create": false,
      "endpoint": "SUPER_ADMIN_SETTINGS_PATH",
      "permission": "super_admin.settings.read",
      "writePermission": "super_admin.settings.write"
    },
    "appointments": {
      "label": "Appointments",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_APPOINTMENTS_PATH",
      "permission": "super_admin.tenants.read",
      "writePermission": "super_admin.tenants.write"
    },
    "stylists": {
      "label": "Stylists",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_STYLISTS_PATH",
      "permission": "super_admin.tenants.read",
      "writePermission": "super_admin.tenants.write"
    },
    "sessions": {
      "label": "Sessions",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_SESSIONS_PATH",
      "permission": "super_admin.users.read",
      "writePermission": "super_admin.users.write"
    },
    "files": {
      "label": "Uploaded files",
      "fields": [],
      "editable": false,
      "endpoint": "SUPER_ADMIN_FILES_PATH",
      "permission": "super_admin.users.read",
      "writePermission": "super_admin.users.write"
    },
    "fees": {
      "label": "Platform fees",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_FEES_PATH",
      "permission": "super_admin.fees.read",
      "writePermission": "super_admin.fees.write"
    },
    "gst-codes": {
      "label": "GST codes",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_GST_CODES_PATH",
      "permission": "super_admin.gst_codes.read",
      "writePermission": "super_admin.gst_codes.write"
    },
    "rewards": {
      "label": "Reward policy",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_REWARDS_PATH",
      "permission": "super_admin.rewards.read",
      "writePermission": "super_admin.rewards.write"
    },
    "memberships": {
      "label": "Customer memberships",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_MEMBERSHIPS_PATH",
      "permission": "super_admin.memberships.read",
      "writePermission": "super_admin.memberships.write"
    },
    "offers": {
      "label": "Offers & promotions",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_OFFERS_PATH",
      "permission": "super_admin.offers.read",
      "writePermission": "super_admin.offers.write"
    },
    "salon-offers": {
      "label": "Salon offers",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_SALON_OFFERS_PATH",
      "permission": "super_admin.salon_offers.read",
      "writePermission": "super_admin.salon_offers.write"
    },
    "campaigns": {
      "label": "Growth & campaigns",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_CAMPAIGNS_PATH",
      "permission": "super_admin.campaigns.read",
      "writePermission": "super_admin.campaigns.write"
    },
    "reviews": {
      "label": "Review moderation",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_REVIEWS_PATH",
      "permission": "super_admin.reviews.read",
      "writePermission": "super_admin.reviews.write"
    },
    "notifications": {
      "label": "Notifications",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_NOTIFICATIONS_PATH",
      "permission": "super_admin.notifications.read",
      "writePermission": "super_admin.notifications.write"
    },
    "menus": {
      "label": "Dynamic menus",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_MENUS_PATH",
      "permission": "super_admin.menus.read",
      "writePermission": "super_admin.menus.write"
    },
    "tenant-categories": {
      "label": "Tenant categories",
      "fields": [],
      "editable": true,
      "endpoint": "SUPER_ADMIN_TENANT_CATEGORIES_PATH",
      "permission": "super_admin.tenant_categories.read",
      "writePermission": "super_admin.tenant_categories.write"
    }
  }
} as const;
/** The Super Admin sidebar, grouped. Each slug must be a released module above; the shell draws an icon per
    slug and hides any slug the signed-in admin lacks the read permission for. Order here is the display order. */
export const navGroups = [
  {label: 'Overview', slugs: ['dashboard']},
  {label: 'Marketplace', slugs: ['tenants', 'categories', 'appointments']},
  {label: 'People', slugs: ['users', 'stylists']},
  {label: 'Commercial', slugs: ['plans', 'fees', 'gst-codes', 'rewards', 'memberships', 'offers', 'salon-offers', 'campaigns']},
  {label: 'Trust & support', slugs: ['reviews']},
  {label: 'Platform', slugs: ['notifications', 'menus', 'tenant-categories', 'settings', 'reports', 'audit']},
] as const;

/** `options` limits the field to a list, which the form shows as a select and the save checks; `defaultValue` fills the add form. */
type Field={name:string;type:string;options?:readonly string[];defaultValue?:string};
export type Module={label:string;fields:readonly Field[];editable:boolean;create?:boolean;edit?:boolean;endpoint:string;permission:string;writePermission:string};
// The Overview's endpoint arrives in a later phase: it is neither linked nor served until then.
const released:Record<string,readonly string[]>={
  SUPER_ADMIN:['dashboard','tenants','users','plans','subscriptions','categories','audit','reports','settings','appointments','stylists','sessions','files','fees','gst-codes','rewards','memberships','offers','salon-offers','campaigns','reviews','notifications','menus','tenant-categories'],
};
export function moduleFor(role:string,slug:string):Module|undefined {if(!Object.hasOwn(released,role)||!released[role].includes(slug))return undefined;const groups=modules as unknown as Record<string,Record<string,Module>>;const group=Object.hasOwn(groups,role)?groups[role]:undefined;return group&&Object.hasOwn(group,slug)?group[slug]:undefined;}
