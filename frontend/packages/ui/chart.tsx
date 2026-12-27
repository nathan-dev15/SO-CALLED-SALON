/**
 * Charts drawn by hand in SVG. No chart library: Recharts, Chart.js, Nivo and ApexCharts all write inline
 * styles, which `style-src 'self'` refuses, and each is a runtime dependency this project does not take.
 * Geometry is in SVG attributes (x, y, width, height, points), which are attributes and not CSS, so nothing
 * here needs a style attribute; colour and type size come from tokens.css.
 *
 * Each chart is `role="img"` with an `aria-label` that says the same thing in words, because a picture of the
 * numbers is not the numbers.
 */
/** `tick` is what is written under a bar when the full label is too long; an empty one writes nothing. */
export type Point = {label: string; value: number; tick?: string};
const round = (value: number) => Math.round(value * 100) / 100;
const trend = (values: number[]) => {
  const [first, last] = [values[0] ?? 0, values[values.length - 1] ?? 0];
  return last > first ? 'rising' : last < first ? 'falling' : 'flat';
};

/** A line over time, 100×32 in its own units, scaled by the width of whatever holds it. */
export function Sparkline({values, label, format = String}: {values: number[]; label: string; format?: (value: number) => string}) {
  const usable = values.filter((value) => Number.isFinite(value));
  if (usable.length < 2) return <p className="ui-muted">{label}: not enough history to draw yet.</p>;
  const [low, high] = [Math.min(...usable), Math.max(...usable)];
  const span = high - low;
  const step = 100 / (usable.length - 1);
  // A week where nothing changed is a line through the middle, not one lying on the floor.
  const y = (value: number) => (span === 0 ? 16 : round(30 - ((value - low) / span) * 28));
  const points = usable.map((value, index) => `${round(index * step)},${y(value)}`);
  const summary = `${label}: ${usable.length} points, ${trend(usable)} from ${format(usable[0] as number)} to ${format(usable[usable.length - 1] as number)}. Lowest ${format(low)}, highest ${format(high)}.`;
  return <svg viewBox="0 0 100 32" className="ui-chart" role="img" aria-label={summary}>
    <path className="ui-chart-area" d={`M0,32 L${points.join(' L')} L100,32 Z`} />
    <polyline className="ui-chart-line" points={points.join(' ')} vectorEffect="non-scaling-stroke" />
  </svg>;
}

/** Upright bars with their names underneath, the prototype's `.chart` in SVG so the labels scale with it. */
export function BarChart({data, label, format = String}: {data: Point[]; label: string; format?: (value: number) => string}) {
  const usable = data.filter((point) => Number.isFinite(point.value));
  if (usable.length === 0) return <p className="ui-muted">{label}: nothing to show yet.</p>;
  const high = Math.max(...usable.map((point) => point.value), 0) || 1;
  const [slot, bar, floor] = [28, 18, 82];
  const summary = `${label}: ${usable.map((point) => `${point.label} ${format(point.value)}`).join(', ')}.`;
  return <svg viewBox={`0 0 ${usable.length * slot} 100`} className="ui-chart" role="img" aria-label={summary}>
    <line className="ui-chart-axis" x1="0" y1={floor} x2={usable.length * slot} y2={floor} />
    {usable.map((point, index) => {
      const height = Math.max(2, round((Math.max(0, point.value) / high) * (floor - 6)));
      return <g key={point.label}>
        <rect className="ui-chart-bar" x={index * slot + (slot - bar) / 2} y={round(floor - height)} width={bar} height={height} rx="3" />
        <text className="ui-chart-label" x={index * slot + slot / 2} y="94" textAnchor="middle">{point.tick ?? point.label}</text>
      </g>;
    })}
  </svg>;
}
