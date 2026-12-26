import Link from 'next/link';
import {Skeleton, Sparkline} from '@salon/ui';
import styles from '../management/screens.module.css';
import type {Overview} from '../management/repository';

export const PENDING_QUEUE = '/dashboard/tenants?status=pending';

/**
 * The Super Admin overview. In five seconds: is anything waiting? Five KPI cards, then a two-column band —
 * a "needs attention" panel linking into the pending-approval queue, and a 30-day booking sparkline.
 * Zero is a real value and is shown as `0`, never a dash. If the counts could not be read the cards are
 * replaced by one alert and skeleton bars, not five broken zeros.
 */
export function Dashboard({overview}: {overview: Overview}) {
  const {counts, trend} = overview;
  if (!counts) {
    return (
      <div className="grid gap-4">
        <p role="alert" className="ui-card ui-pill-bad">Service unavailable or invalid response. No live data displayed.</p>
        <div className="grid gap-4 md:grid-cols-3">
          {[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} rows={2} card label="Loading dashboard figures…" />)}
        </div>
      </div>
    );
  }
  const pending = counts.salons_pending;
  const suspended = counts.salons_suspended;
  return (
    <div className={styles.stack}>
      <div className={styles.stats}>
        <Link href={PENDING_QUEUE} className={styles.stat}>
          <span>Salons pending approval</span>
          <strong>{pending}</strong>
          <small>{pending > 0 ? 'Needs your review' : 'All clear'}</small>
        </Link>
        <Stat label="Active salons" value={counts.salons_active} />
        <Stat label="Suspended salons" value={suspended} bad={suspended > 0} />
        <Stat label="Total customers" value={counts.total_customers} />
        <Stat label="Bookings (last 30 days)" value={counts.bookings_last_30_days} />
      </div>
      <div className={styles.columns}>
        <section aria-labelledby="attention-head" className={styles.panel} data-attention={pending > 0 || undefined}>
          <h2 id="attention-head">Needs attention</h2>
          {pending > 0 ? (
            <p>
              {pending === 1 ? 'One salon is' : `${pending} salons are`} waiting for approval.{' '}
              <Link href={PENDING_QUEUE} className="tap">Review the queue</Link>
            </p>
          ) : (
            <p className="ui-muted">Nothing is waiting. No salons are pending approval.</p>
          )}
        </section>
        <section aria-labelledby="trend-head" className={styles.panel}>
          <h2 id="trend-head">Bookings, last 30 days</h2>
          <div className="mt-3">
            <Sparkline values={trend.map((point) => point.value)} label="Daily bookings over the last 30 days" />
          </div>
        </section>
      </div>
    </div>
  );
}

function Stat({label, value, bad}: {label: string; value: number; bad?: boolean}) {
  return (
    <div className={styles.stat} data-tone={bad ? 'bad' : undefined}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
