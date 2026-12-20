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
  if (slug === 'reports') return reportMetrics(raw);
  return raw;
}

type Row = {id: string; values: Record<string, unknown>};

function rowsOf(raw: unknown): Row[] | undefined {
  if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) return undefined;
  const rows = (raw as {rows?: unknown}).rows;
  return Array.isArray(rows) ? (rows as Row[]) : undefined;
}

/** Totals over the 30 daily rows of GET /api/v1/admin/reports. A malformed row counts as zero. */
export function reportMetrics(raw: unknown): unknown {
  const rows = rowsOf(raw);
  if (!rows) return raw;
  const total = (key: string) => rows.reduce((sum, row) => sum + (Number(row.values?.[key]) || 0), 0);
  return {
    ...(raw as object),
    metrics: [
      {label: 'Revenue (30 days)', value: total('revenue').toFixed(2)},
      {label: 'Bookings (30 days)', value: total('bookings')},
      {label: 'New salons (30 days)', value: total('new_salons')},
    ],
  };
}
