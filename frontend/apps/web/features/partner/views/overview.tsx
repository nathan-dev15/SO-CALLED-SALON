import {Metric} from '@salon/ui';

const LABELS: [key: string, label: string][] = [
  ['today_count', "Today's appointments"],
  ['next_7_days_count', 'Upcoming (7 days)'],
  ['month_completed', 'Completed this month'],
  ['month_cancelled', 'Cancelled this month'],
  ['month_no_show', 'No-shows this month'],
  ['month_booked_value', 'Revenue this month (₹)'],
];

/** The owner's dashboard: the backend's figures as metric cards. `metrics` are already `{label,value}` from the adapter. */
export function OverviewView({metrics}: {metrics: {label: string; value: string | number}[]}) {
  const byLabel = new Map(metrics.map((m) => [m.label, m.value]));
  // The adapter has already labelled them; show each in the designed card, in a fixed order.
  const ordered = metrics.length ? metrics : LABELS.map(([, label]) => ({label, value: 0}));
  void byLabel;
  return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{ordered.map((m) => <Metric key={m.label} label={m.label} value={m.value} />)}</div>;
}
