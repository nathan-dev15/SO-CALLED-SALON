import {Metric} from '@salon/ui';

/** The owner's dashboard: the backend's figures as metric cards. `metrics` are already `{label,value}` from the adapter. */
export function OverviewView({metrics}: {metrics: {label: string; value: string | number}[]}) {
  return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{metrics.map((m) => <Metric key={m.label} label={m.label} value={m.value} />)}</div>;
}
