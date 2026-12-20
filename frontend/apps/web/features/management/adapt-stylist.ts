const STYLIST_DASHBOARD_LABELS: Record<string, string> = {
  today_count: "Today's appointments",
  next_7_days_count: 'Upcoming (7 days)',
};

export function adaptStylistResponse(slug: string, raw: unknown): unknown {
  if (slug === 'dashboard' && raw !== null && typeof raw === 'object' && !Array.isArray(raw)) {
    const d = raw as Record<string, unknown>;
    const metrics = Object.entries(STYLIST_DASHBOARD_LABELS)
      .filter(([k]) => k in d)
      .map(([k, label]) => ({label, value: d[k] as string | number}));
    return {metrics};
  }
  if (slug === 'appointments' && Array.isArray(raw)) {
    const rows = (raw as Record<string, unknown>[]).map(({id, services, ...rest}) => ({
      id: String(id),
      values: {
        ...rest,
        services: Array.isArray(services) ? (services as string[]).join(', ') : String(services ?? ''),
      },
    }));
    return {rows};
  }
  if (slug === 'calendar' && Array.isArray(raw)) {
    const events = (raw as Record<string, unknown>[]).map(item => ({
      ...item,
      start: item.starts_at,
      end: item.ends_at,
      stylist_id: '',
      stylist_name: '',
    }));
    return {events};
  }
  return raw;
}
