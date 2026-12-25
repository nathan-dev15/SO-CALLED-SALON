/**
 * Loading placeholders, ported from the prototype's shimmer. The shimmer moves only inside `motion-safe:`
 * (which Tailwind compiles to `@media (prefers-reduced-motion: no-preference)`); the grey bar is all that a
 * reader who asked for less motion sees. The keyframes live in tokens.css — a style attribute is not allowed.
 */
const bar = 'ui-skeleton ui-skeleton-shimmer motion-safe:animate-[ui-shimmer_1.6s_linear_infinite]';
const widths = ['w-full', 'w-4/5', 'w-3/5', 'w-2/3'];
/** `rows` bars for a list, or one taller block with `card`. The label is read out instead of the empty shape. */
export function Skeleton({rows = 3, card = false, label = 'Loading…'}: {rows?: number; card?: boolean; label?: string}) {
  return <div role="status" aria-busy="true" className={`grid gap-4 ${card ? 'ui-card' : ''}`.trimEnd()}>
    <span className="ui-sr-only">{label}</span>
    {card && <span aria-hidden="true" className={`${bar} h-20`} />}
    {Array.from({length: Math.max(0, rows)}, (_, index) => <span key={index} aria-hidden="true" className={`${bar} ${widths[index % widths.length]}`} />)}
  </div>;
}
