/**
 * The one query-key factory. A screen never writes a key literal.
 *
 * The convention, which is also the collision rule:
 *
 *  1. Segment 1 is the owning domain. Kavya writes keys only under `salons`, `booking` and
 *     `customer`; Manoj only under `partner` and `stylist`. Neither adds a key to the
 *     other's namespace and neither invalidates across the boundary. That is how two people
 *     can work in the same sprint without a conflict that matters.
 *  2. No tenant or salon id comes from the device. The server establishes tenancy from the
 *     session. A partner key never contains a tenant id; if one appeared it would mean a
 *     screen was sending one.
 *  3. An identity change clears everything — `queryClient.clear()`, never selective
 *     invalidation, because a stale key is a data leak.
 *  4. A write invalidates the narrowest prefix that covers it.
 */

export const qk = {
  session: () => ['session'] as const,

  // -- Kavya's namespaces ---------------------------------------------------
  salons: {
    all: () => ['salons'] as const,
    list: (p: { readonly cursor?: string; readonly city?: string; readonly q?: string }) =>
      ['salons', 'list', p] as const,
    detail: (salonId: string) => ['salons', 'detail', salonId] as const,
  },
  booking: {
    all: () => ['booking'] as const,
    availability: (p: {
      readonly salonId: string;
      readonly serviceIds: readonly string[];
      readonly stylistId: string | null;
      /** YYYY-MM-DD in India time, as `AvailabilityRequest.date` expects. */
      readonly date: string;
    }) => ['booking', 'availability', p] as const,
  },
  customer: {
    all: () => ['customer'] as const,
    appointments: () => ['customer', 'appointments'] as const,
    profile: () => ['customer', 'profile'] as const,
  },

  // -- Manoj's namespaces ---------------------------------------------------
  partner: {
    all: () => ['partner'] as const,
    dashboard: () => ['partner', 'dashboard'] as const,
    customers: () => ['partner', 'customers'] as const,
    appointments: (p: { readonly date: string }) => ['partner', 'appointments', p] as const,
    calendar: (p: { readonly from: string; readonly to: string }) =>
      ['partner', 'calendar', p] as const,
    stylistCalendar: (p: {
      readonly stylistId: string;
      readonly from: string;
      readonly to: string;
    }) => ['partner', 'stylistCalendar', p] as const,
    workingHours: () => ['partner', 'workingHours'] as const,
    holidays: () => ['partner', 'holidays'] as const,
    stylists: () => ['partner', 'stylists'] as const,
    services: () => ['partner', 'services'] as const,
    categories: () => ['partner', 'categories'] as const,
    salon: () => ['partner', 'salon'] as const,
  },
  stylist: {
    all: () => ['stylist'] as const,
    dashboard: () => ['stylist', 'dashboard'] as const,
    appointments: () => ['stylist', 'appointments'] as const,
    calendar: (p: { readonly from: string; readonly to: string }) =>
      ['stylist', 'calendar', p] as const,
    availability: () => ['stylist', 'availability'] as const,
    profile: () => ['stylist', 'profile'] as const,
  },
} as const;

/** The domains, so a reviewer can check rule 1 mechanically. */
export const QUERY_DOMAINS = [
  'session',
  'salons',
  'booking',
  'customer',
  'partner',
  'stylist',
] as const;

export type QueryDomain = (typeof QUERY_DOMAINS)[number];
