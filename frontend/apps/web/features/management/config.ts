import {categories} from '../marketplace/model';
const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'] as const;
export const modules = {
  "TENANT_ADMIN": {
    "dashboard": {
      "label": "Overview",
      "fields": [],
      "editable": false,
      "endpoint": "TENANT_ADMIN_DASHBOARD_PATH",
      "permission": "tenant_admin.dashboard.read",
      "writePermission": "tenant_admin.dashboard.write"
    },
    "salon": {
      "label": "Shop profile",
      "fields": [
        {
          "name": "name",
          "type": "text",
          "maxLength": 120
        },
        {
          "name": "address",
          "type": "text"
        },
        {
          "name": "phone",
          "type": "text",
          "maxLength": 30
        }
      ],
      "editable": true,
      "singleton": true,
      "endpoint": "TENANT_ADMIN_SALON_PATH",
      "permission": "tenant_admin.salon.read",
      "writePermission": "tenant_admin.salon.write"
    },
    "branches": {
      "label": "Branches",
      "fields": [
        {
          "name": "name",
          "type": "text",
          "maxLength": 120
        },
        {
          "name": "address",
          "type": "text"
        },
        {
          "name": "phone",
          "type": "text",
          "maxLength": 30
        }
      ],
      "editable": true,
      "endpoint": "TENANT_ADMIN_BRANCHES_PATH",
      "permission": "tenant_admin.branches.read",
      "writePermission": "tenant_admin.branches.write"
    },
    "categories": {
      "label": "Categories",
      "fields": [],
      "editable": false,
      "columns": [
        {
          "name": "name",
          "type": "text"
        },
        {
          "name": "description",
          "type": "text"
        }
      ],
      "endpoint": "TENANT_ADMIN_CATEGORIES_PATH",
      "permission": "tenant_admin.categories.read",
      "writePermission": "tenant_admin.categories.write"
    },
    "services": {
      "label": "Services",
      "fields": [
        {
          "name": "name",
          "type": "text",
          "maxLength": 120
        },
        {
          "name": "price",
          "type": "number"
        },
        {
          "name": "duration_minutes",
          "type": "number"
        },
        {
          "name": "category",
          "type": "text",
          "options": categories
        }
      ],
      "editable": true,
      "endpoint": "TENANT_ADMIN_SERVICES_PATH",
      "permission": "tenant_admin.services.read",
      "writePermission": "tenant_admin.services.write"
    },
    "stylists": {
      "label": "Stylists",
      "fields": [
        {
          "name": "name",
          "type": "text",
          "maxLength": 120
        },
        {
          "name": "email",
          "type": "email",
          "maxLength": 254
        }
      ],
      "editable": true,
      "endpoint": "TENANT_ADMIN_STYLISTS_PATH",
      "permission": "tenant_admin.stylists.read",
      "writePermission": "tenant_admin.stylists.write"
    },
    "stylist-pricing": {
      "label": "Stylist pricing & capacity",
      "fields": [],
      "editable": false,
      "endpoint": "TENANT_ADMIN_STYLIST_PRICING_PATH",
      "permission": "tenant_admin.stylist-pricing.read",
      "writePermission": "tenant_admin.stylist-pricing.write"
    },
    "working-hours": {
      "label": "Working hours",
      "fields": [
        {
          "name": "day",
          "type": "text",
          "options": weekdays
        },
        {
          "name": "start",
          "type": "time"
        },
        {
          "name": "end",
          "type": "time"
        }
      ],
      "editable": true,
      "endpoint": "TENANT_ADMIN_WORKING_HOURS_PATH",
      "permission": "tenant_admin.working-hours.read",
      "writePermission": "tenant_admin.working-hours.write"
    },
    "availability": {
      "label": "Availability",
      "fields": [],
      "editable": true,
      "endpoint": "TENANT_ADMIN_AVAILABILITY_PATH",
      "permission": "tenant_admin.working-hours.read",
      "writePermission": "tenant_admin.working-hours.write"
    },
    "holidays": {
      "label": "Holidays",
      "fields": [
        {
          "name": "name",
          "type": "text",
          "maxLength": 120
        },
        {
          "name": "date",
          "type": "date"
        }
      ],
      "editable": true,
      "endpoint": "TENANT_ADMIN_HOLIDAYS_PATH",
      "permission": "tenant_admin.holidays.read",
      "writePermission": "tenant_admin.holidays.write"
    },
    "stylist-day-off": {
      "label": "Stylist day off",
      "fields": [],
      "editable": true,
      "endpoint": "TENANT_ADMIN_STYLISTS_PATH",
      "permission": "tenant_admin.stylist-day-off.read",
      "writePermission": "tenant_admin.stylist-day-off.write"
    },
    "customers": {
      "label": "Customers",
      "fields": [],
      "editable": false,
      "columns": [
        {"name": "name", "type": "text"},
        {"name": "email", "type": "text"},
        {"name": "appointment_count", "type": "number"},
        {"name": "last_appointment_at", "type": "text"}
      ],
      "endpoint": "TENANT_ADMIN_CUSTOMERS_PATH",
      "permission": "tenant_admin.customers.read",
      "writePermission": "tenant_admin.customers.write"
    },
    "subscriptions": {
      "label": "Subscription",
      "fields": [],
      "editable": false,
      "endpoint": "TENANT_ADMIN_SUBSCRIPTIONS_PATH",
      "permission": "tenant_admin.subscriptions.read",
      "writePermission": "tenant_admin.subscriptions.write"
    },
    "appointments": {
      "label": "Appointments",
      "fields": [],
      "editable": false,
      "columns": [
        {"name": "starts_at", "type": "text"},
        {"name": "ends_at", "type": "text"},
        {"name": "status", "type": "text"},
        {"name": "stylist_name", "type": "text"},
        {"name": "customer_name", "type": "text"},
        {"name": "total", "type": "text"}
      ],
      "endpoint": "TENANT_ADMIN_APPOINTMENTS_PATH",
      "permission": "tenant_admin.appointments.read",
      "writePermission": "tenant_admin.appointments.write"
    },
    "calendar": {
      "label": "Calendar",
      "fields": [],
      "editable": false,
      "endpoint": "TENANT_ADMIN_CALENDAR_PATH",
      "permission": "tenant_admin.calendar.read",
      "writePermission": "tenant_admin.calendar.write"
    },
    "stylist-calendar": {
      "label": "Stylist calendar",
      "fields": [],
      "editable": false,
      "endpoint": "TENANT_ADMIN_STYLIST_CALENDAR_PATH",
      "permission": "tenant_admin.stylist-calendar.read",
      "writePermission": "tenant_admin.stylist-calendar.write"
    },
    "offers": {
      "label": "Offers",
      "fields": [],
      "editable": true,
      "endpoint": "TENANT_ADMIN_OFFERS_PATH",
      "permission": "tenant_admin.offers.read",
      "writePermission": "tenant_admin.offers.write"
    }
  },
  "STYLIST": {
    "dashboard": {
      "label": "Overview",
      "fields": [],
      "editable": false,
      "endpoint": "STYLIST_DASHBOARD_PATH",
      "permission": "stylist.dashboard.read",
      "writePermission": "stylist.dashboard.write"
    },
    "appointments": {
      "label": "My appointments",
      "fields": [],
      "editable": false,
      "columns": [
        {"name": "starts_at", "type": "text"},
        {"name": "ends_at", "type": "text"},
        {"name": "status", "type": "text"},
        {"name": "customer_first_name", "type": "text"},
        {"name": "services", "type": "text"}
      ],
      "endpoint": "STYLIST_APPOINTMENTS_PATH",
      "permission": "stylist.appointments.read",
      "writePermission": "stylist.appointments.write"
    },
    "calendar": {
      "label": "My calendar",
      "fields": [],
      "editable": false,
      "endpoint": "STYLIST_CALENDAR_PATH",
      "permission": "stylist.calendar.read",
      "writePermission": "stylist.calendar.write"
    },
    "availability": {
      "label": "Availability",
      "fields": [
        {
          "name": "day",
          "type": "text",
          "options": weekdays
        },
        {
          "name": "start",
          "type": "time"
        },
        {
          "name": "end",
          "type": "time"
        }
      ],
      "editable": true,
      "endpoint": "STYLIST_AVAILABILITY_PATH",
      "permission": "stylist.availability.read",
      "writePermission": "stylist.availability.write"
    },
    "day-off": {
      "label": "Day off",
      "fields": [],
      "editable": true,
      "endpoint": "STYLIST_DAY_OFF_PATH",
      "permission": "stylist.day-off.read",
      "writePermission": "stylist.day-off.write"
    },
    "profile": {
      "label": "My profile",
      "fields": [
        {
          "name": "name",
          "type": "text",
          "maxLength": 120
        },
        {
          "name": "phone",
          "type": "text",
          "maxLength": 30
        }
      ],
      "editable": true,
      "singleton": true,
      "endpoint": "STYLIST_PROFILE_PATH",
      "permission": "stylist.profile.read",
      "writePermission": "stylist.profile.write"
    }
  }
} as const;
/** `maxLength` is the backend's limit, counted in characters after trimming. */
type Column={name:string;type:string;options?:readonly string[];maxLength?:number};
/** `columns` names the values a read-only screen must receive; editable screens use `fields`. */
export type Module={label:string;fields:readonly Column[];columns?:readonly Column[];editable:boolean;singleton?:boolean;endpoint:string;permission:string;writePermission:string};
// Screens whose endpoints exist (Phase 3). The others are neither linked nor served until their phase.
const released:Record<string,readonly string[]>={
  TENANT_ADMIN:['salon','branches','categories','services','stylists','working-hours','availability','holidays','stylist-day-off','dashboard','appointments','calendar','stylist-calendar','customers','subscriptions','offers'],
  STYLIST:['dashboard','appointments','calendar','availability','day-off','profile'],
};
export function moduleFor(role:string,slug:string):Module|undefined {if(typeof role!=='string'||typeof slug!=='string'||!Object.hasOwn(modules,role)||!released[role]?.includes(slug))return undefined;const group=(modules as unknown as Record<string,Record<string,Module>>)[role];return Object.hasOwn(group,slug)?group[slug]:undefined;}
