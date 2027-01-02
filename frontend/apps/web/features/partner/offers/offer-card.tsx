import {plural} from '../calendar/dates';
import {daysUntil, headline, hoursText, money, shortDay, stateOf} from './rules';
import type {Offer} from './types';
import type {OffersState} from './useOffers';
import shared from './offers-page.module.css';
import styles from './offer-list.module.css';

export function OfferCard({offer, state}: {offer: Offer; state: OffersState}) {
  const {today} = state;
  const status = stateOf(offer, today);
  const price = state.priceOf(offer);
  const daysLeft = daysUntil(today, offer.end) + 1;
  const length = daysUntil(offer.start, offer.end) + 1;
  const passed = Math.max(0, daysUntil(offer.start, today) + 1);
  const when =
    status === 'Live'
      ? daysLeft === 1
        ? 'Last day'
        : `${daysLeft} days left`
      : status === 'Scheduled'
        ? `Starts in ${plural(daysUntil(today, offer.start), 'day')}`
        : status === 'Ended'
          ? `Ended ${shortDay(offer.end)}`
          : '';
  const flip = offer.active ? 'Pause' : 'Turn on';

  return (
    <article aria-label={offer.name} data-state={status} className={`${shared.ticket} ${styles.card}`}>
      <div className={styles.top}>
        <p className={styles.status}>
          <strong className={styles.statusLabel}>{status}</strong>
          <span>{when}</span>
        </p>
        <p className={styles.headline}>{headline(offer)}</p>
        <h2 className={styles.name}>{offer.name}</h2>
      </div>
      <div className={shared.tear} aria-hidden="true" />
      <div className={styles.body}>
        <div className={styles.price}>
          <strong>{price.names}</strong>
          <span className={styles.priceRight}>
            <strong className={styles.pricePay}>{money(price.pay)}</strong>
            <s className={styles.priceRegular}>{money(price.regular)}</s>
          </span>
        </div>
        <div>
          <div className={styles.bar} aria-hidden="true">
            <span className={styles.barFill} data-pct={Math.round(Math.min(100, (passed / length) * 100) / 5) * 5} />
          </div>
          <p className={styles.meta}>
            {shortDay(offer.start)} – {shortDay(offer.end)}
            <br />
            {hoursText(offer)} · {state.stylistName(offer.stylistId)}
          </p>
        </div>
        {status === 'Blocked' ? (
          <p className={styles.blocked}>
            SO-CALLED has blocked this offer. Contact support to have it reviewed.
          </p>
        ) : (
          <div className={styles.actions}>
            {status === 'Ended' ? (
              <button
                type="button"
                className={shared.btnPlain}
                aria-label={`Run ${offer.name} again with new dates`}
                onClick={() => state.runAgain(offer)}
              >
                Run again
              </button>
            ) : (
              <>
                <button
                  type="button"
                  className={shared.btnPlain}
                  aria-label={`Edit ${offer.name}`}
                  onClick={() => state.edit(offer)}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className={shared.btnPlain}
                  aria-label={`${flip} ${offer.name}`}
                  onClick={() => state.toggle(offer)}
                >
                  {flip}
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
