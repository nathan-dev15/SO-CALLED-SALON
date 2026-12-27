import type {Point} from '@salon/ui';
import styles from './reports.module.css';

const [WIDTH, HEIGHT, FLOOR, TOP, LEFT] = [640, 240, 206, 16, 8];
const round = (value: number) => Math.round(value * 100) / 100;

/** A line or bars in plain SVG: the content policy refuses the inline styles chart libraries write. */
export function TrendChart({points, kind, label, format}: {points: Point[]; kind: 'line' | 'bar'; label: string; format: (value: number) => string}) {
  const high = Math.max(...points.map((p) => p.value), 0) || 1;
  const slot = (WIDTH - LEFT * 2) / points.length;
  const x = (i: number) => round(LEFT + slot * i + slot / 2);
  const y = (value: number) => round(FLOOR - (value / high) * (FLOOR - TOP));
  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className={styles.chart} role="img" aria-label={`${label}: ${points.map((p) => `${p.label} ${format(p.value)}`).join(', ')}.`}>
      {[TOP, (TOP + FLOOR) / 2, FLOOR].map((line) => <line key={line} className={styles.grid} x1="0" y1={line} x2={WIDTH} y2={line} />)}
      {kind === 'line' && <polyline className={styles.line} points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')} />}
      {points.map((p, i) => (
        <g key={p.label}>
          {kind === 'line'
            ? <circle className={styles.dot} cx={x(i)} cy={y(p.value)} r="4" />
            : <rect className={styles.bar} x={round(x(i) - slot * 0.3)} y={y(p.value)} width={round(slot * 0.6)} height={round(FLOOR - y(p.value))} rx="4" />}
          <text className={styles.tick} x={x(i)} y={HEIGHT - 12} textAnchor="middle">{p.tick}</text>
        </g>
      ))}
      {/* Drawn last, so a tooltip is never under a neighbouring mark. The whole column answers the mouse. */}
      {points.map((p, i) => {
        const text = `${p.label}: ${format(p.value)}`;
        const width = text.length * 7 + 16;
        const middle = Math.min(Math.max(x(i), width / 2), WIDTH - width / 2);
        const top = Math.max(0, y(p.value) - 34);
        return (
          <g key={p.label} className={styles.hover}>
            <rect className={styles.hit} x={round(x(i) - slot / 2)} y="0" width={round(slot)} height={HEIGHT} />
            <g className={styles.tip}>
              <rect x={round(middle - width / 2)} y={top} width={width} height="24" rx="6" />
              <text x={round(middle)} y={top + 16} textAnchor="middle">{text}</text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}
