import {EmptyState, Metric} from '@salon/ui';

/** The owner's plan, shown as summary cards. The adapter turns the one subscription row into `{label,value}` tiles. */
export function SubscriptionView({metrics}: {metrics: {label: string; value: string | number}[]}) {
  if (metrics.length === 0) return <EmptyState title="No active subscription" body="Your salon has no plan yet. Contact support to choose one." />;
  return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{metrics.map((m) => <Metric key={m.label} label={m.label} value={m.value} />)}</div>;
}
