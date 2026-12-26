/**
 * Pure response adapters for S5-T1/S5-T2 endpoints (no server-only imports).
 *
 * The new backend routes return flat objects or plain arrays rather than the
 * {rows, metrics, events} shape that parseData expects. These functions bridge
 * the two formats so the rest of the data-fetching layer stays unchanged.
 */

import {termLabel} from '@salon/ui/format';

const DASHBOARD_LABELS: Record<string, string> = {
  today_count: "Today's appointments",
  next_7_days_count: 'Upcoming (7 days)',
  month_completed: 'Month completed',
  month_cancelled: 'Month cancelled',
  month_no_show: 'Month no-show',
  month_booked_value: 'Month revenue (₹)',
};

const SUBSCRIPTION_LABELS: [key: string, label: string][] = [
  ['plan_name', 'Plan'],
  ['price', 'Price (₹)'],
  ['billing_interval', 'Term'],
  ['subscription_status', 'Status'],
];

/** GET /api/v1/partner/subscriptions returns one row; show its fields as the screen's summary tiles. */
export function subscriptionMetrics(raw: unknown): unknown {
  if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) return raw;
  const rows = (raw as {rows?: unknown}).rows;
  const first: unknown = Array.isArray(rows) ? rows[0] : undefined;
  const values = first !== null && typeof first === 'object' ? (first as {values?: Record<string, unknown>}).values : undefined;
  if (!values) return raw;
  const metrics = SUBSCRIPTION_LABELS.filter(([key]) => values[key] !== undefined && values[key] !== '')
    .map(([key, label]) => ({label: key === 'billing_interval' ? 'Term' : label, value: key === 'billing_interval' ? termLabel(String(values[key])) : (values[key] as string | number)}));
  return {...raw, metrics};
}

/** A list of names (an appointment's services) becomes one text, as on the stylist screen. */
function joinNames(value: unknown): unknown {
  return Array.isArray(value) ? value.join(', ') : value;
}

export function adaptOwnerResponse(slug: string, raw: unknown): unknown {
  if (slug === 'subscriptions') return subscriptionMetrics(raw);
  if (slug === 'dashboard' && raw !== null && typeof raw === 'object' && !Array.isArray(raw)) {
    const d = raw as Record<string, unknown>;
    const metrics = Object.entries(DASHBOARD_LABELS)
      .filter(([k]) => k in d)
      .map(([k, label]) => ({label, value: d[k] ?? 0}));
    return {metrics};
  }

  if ((slug === 'appointments' || slug === 'customers') && Array.isArray(raw)) {
    const rows = raw.map((item: Record<string, unknown>) => {
      const {id, ...values} = item;
      // The backend sends an appointment's services as an array; a row value may only be a scalar.
      if (slug === 'appointments' && 'services' in values) values.services = joinNames(values.services);
      // A customer who deleted the account has no email (null). The list parser takes missing text as "", never null.
      if (slug === 'customers' && values.email === null) values.email = '';
      return {id: String(id), values};
    });
    return {rows};
  }

  if ((slug === 'calendar' || slug === 'stylist-calendar') && Array.isArray(raw)) {
    const events = raw.map((item: Record<string, unknown>) => ({
      ...item,
      start: item.starts_at,
      end: item.ends_at,
    }));
    return {events};
  }

  return raw;
}
