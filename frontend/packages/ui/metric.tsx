import type {ReactNode} from 'react';
/**
 * The KPI card both dashboards draw above their table. Lifted from the inline card in
 * apps/admin/features/management/page.tsx (`<div className="rounded-xl border bg-white p-4">…`) and given the
 * prototype's `.metric` shape. With `href` the whole card is the link, so the tap target is the card itself.
 */
export type MetricTone = 'ok' | 'bad';
const tones: Record<MetricTone, string> = {ok: 'ui-metric-ok', bad: 'ui-metric-bad'};
export function Metric({label, value, href, tone, hint, icon}: {label: string; value: ReactNode; href?: string; tone?: MetricTone; hint?: ReactNode; icon?: ReactNode}) {
  const body = <>
    {icon && <span className="ui-square" aria-hidden="true">{icon}</span>}
    <p className="ui-metric-label">{label}</p>
    <strong className={`ui-stat ${tone ? tones[tone] : ''}`.trimEnd()}>{value}</strong>
    {hint && <small className="ui-muted">{hint}</small>}
  </>;
  // A card that links somewhere keeps `tap` so phones give it the 44px responsive.css asks of a standalone link.
  return href ? <a href={href} className="ui-card ui-metric tap">{body}</a> : <div className="ui-card ui-metric">{body}</div>;
}
