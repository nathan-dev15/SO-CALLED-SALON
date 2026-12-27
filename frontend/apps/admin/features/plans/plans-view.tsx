import {money, termLabel, termMonths, type RecordRow} from '@salon/ui';
import {PlanDialog} from './plan-dialog';
import styles from './plans.module.css';

/** The same for every plan: what a salon gets today. It switches nothing on or off. */
const INCLUDED = ['Marketplace listing', 'Real-time booking & queue', 'Staff & service management', 'Reports & insights'];
const COUNT_WORDS = ['One', 'Two', 'Three', 'Four', 'Five', 'Six'];

const str = (row: RecordRow, key: string) => String(row.values[key] ?? '');
const months = (row: RecordRow) => termMonths(str(row, 'billing_interval'));
const price = (row: RecordRow) => Number(row.values.price);

export function PlansView({rows, canWrite}: {rows: RecordRow[]; canWrite: boolean}) {
  // Plans on offer first, shortest and cheapest first; retired ones after them.
  const sorted = [...rows].sort((a, b) => Number(a.values.active === false) - Number(b.values.active === false) || months(a) - months(b) || price(a) - price(b));
  const offered = sorted.filter((row) => row.values.active !== false);
  const longest = Math.max(0, ...offered.map(months));
  // Nothing is "longest" when every plan runs for the same time.
  const marked = offered.some((row) => months(row) < longest) ? longest : -1;
  const count = offered.length;

  return (
    <>
      {count > 0 && (
        <section className={styles.banner}>
          <div>
            <p className={styles.kicker}>Simple, transparent pricing</p>
            <h2>One platform. {COUNT_WORDS[count - 1] ?? count} {count === 1 ? 'way' : 'ways'} to get started.</h2>
            <p>
              {offered.some((row) => months(row) === 1) ? 'Pay for the displayed term.' : 'Pay for the displayed term, not a monthly subscription.'}
              {' '}No online payments during the pilot.
            </p>
          </div>
          <span className={styles.wallet} aria-hidden="true">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 7a2 2 0 0 1 2-2h11v4M4 7v10a2 2 0 0 0 2 2h14V9H6a2 2 0 0 1-2-2ZM16 14h.01" />
            </svg>
          </span>
        </section>
      )}

      {sorted.length === 0 ? (
        <div className={styles.note}>
          <div>
            <h2>No plans yet.</h2>
            <p>Add one before assigning a subscription.</p>
          </div>
        </div>
      ) : (
        <ul className={styles.cards}>
          {sorted.map((row) => {
            const retired = row.values.active === false;
            const highlight = !retired && months(row) === marked;
            const free = price(row) === 0;
            const salons = Number(row.values.salons ?? 0);
            return (
              <li key={row.id} className={styles.plan} data-highlight={highlight || undefined} data-retired={retired || undefined}>
                <div className={styles.planHead}>
                  <h2>{str(row, 'name')}</h2>
                  {highlight && <span className={styles.badge}>Longest term</span>}
                  {retired && <span className={styles.badge}>Retired</span>}
                </div>
                <p className={styles.description}>{str(row, 'description') || '\u00a0'}</p>
                <p className={styles.price}>{free ? 'Free' : money(price(row))}</p>
                <p className={styles.term}>{termLabel(str(row, 'billing_interval'))}{free ? '' : ' · total price'}</p>
                {canWrite && <PlanDialog plan={row} label="Edit plan" className={styles.edit} />}
                <h3>What’s included</h3>
                <ul className={styles.features}>
                  {INCLUDED.map((feature) => <li key={feature}>{feature}</li>)}
                </ul>
                <p className={styles.salons}>{salons === 1 ? '1 salon on this plan' : `${salons} salons on this plan`}</p>
              </li>
            );
          })}
        </ul>
      )}

      <section className={styles.note}>
        <div>
          <h2>Changing a plan</h2>
          <p>Editing a plan changes it for every salon on it. Online payment is not available; you assign plans to salons by hand.</p>
        </div>
      </section>
    </>
  );
}
