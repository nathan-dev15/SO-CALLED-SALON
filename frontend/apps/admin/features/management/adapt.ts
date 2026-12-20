const ADMIN_DASHBOARD_LABELS: Record<string, string> = {
  salons_pending: 'Salons pending approval',
  salons_active: 'Active salons',
  salons_suspended: 'Suspended salons',
  total_customers: 'Total customers',
  bookings_last_30_days: 'Bookings (last 30 days)',
};

export function adaptAdminResponse(slug: string, raw: unknown): unknown {
  if (slug === 'dashboard' && raw !== null && typeof raw === 'object' && !Array.isArray(raw)) {
    const d = raw as Record<string, unknown>;
    const metrics = Object.entries(ADMIN_DASHBOARD_LABELS)
      .filter(([k]) => k in d)
      .map(([k, label]) => ({label, value: d[k] as string | number}));
    return {metrics};
  }
  return raw;
}
