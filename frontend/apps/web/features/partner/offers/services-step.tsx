import {plural} from '../calendar/dates';
import {money} from './rules';
import type {OfferService} from './types';
import type {OfferEditorState} from './useOffers';
import styles from './offer-editor.module.css';

export function ServicesStep({services, editor}: {services: OfferService[]; editor: OfferEditorState}) {
  const {draft, price, change} = editor;
  const chosen = draft.serviceIds;
  return (
    <>
      <div className={styles.serviceList}>
        {services.map((s) => (
          <label key={s.id} className={styles.service}>
            <input
              type="checkbox"
              checked={chosen.includes(s.id)}
              onChange={() =>
                change({
                  serviceIds: chosen.includes(s.id)
                    ? chosen.filter((id) => id !== s.id)
                    : [...chosen, s.id],
                })
              }
            />
            <span className={styles.serviceMeta}>
              <strong className={styles.serviceName}>{s.name}</strong>
              <span className={styles.serviceMin}>{s.minutes} min</span>
            </span>
            <strong className={styles.servicePrice}>{money(s.price)}</strong>
          </label>
        ))}
      </div>
      <p className={styles.serviceSummary}>
        {chosen.length
          ? `${plural(chosen.length, 'service')} · ${price.minutes} min · regular price ${money(price.regular)}`
          : 'Nothing chosen yet'}
      </p>
      {chosen.length > 1 && (
        <p className={styles.serviceNote}>
          This is a package. Customers must book all of these together to get the offer.
        </p>
      )}
    </>
  );
}
