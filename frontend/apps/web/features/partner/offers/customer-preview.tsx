import {headline, money} from './rules';
import type {OfferEditorState} from './useOffers';
import shared from './offers-page.module.css';
import styles from './offer-editor.module.css';

export function CustomerPreview({
  team,
  editor,
  className = '',
}: {
  team: {id: string; name: string}[];
  editor: OfferEditorState;
  className?: string;
}) {
  const {draft, price, discountReady, visit, visitProblem, setVisit} = editor;
  return (
    <section aria-label="Customer preview" className={`${styles.preview} ${className}`}>
      <h2 className={styles.previewTitle}>What the customer sees</h2>
      <div className={shared.ticket}>
        <div className={styles.previewTop}>
          <p className={styles.previewHeadline}>
            {discountReady ? headline(draft) : 'Your discount'}
          </p>
          <p className={styles.previewName}>{draft.name.trim() || 'Your offer'}</p>
        </div>
        <div className={shared.tear} aria-hidden="true" />
        <div className={styles.previewBody}>
          {price.services.map((s) => (
            <p key={s.id} className={styles.previewRow}>
              <span>{s.name}</span>
              <span>{money(s.price)}</span>
            </p>
          ))}
          {price.services.length === 0 && (
            <p className={styles.previewEmpty}>Choose services to see the price.</p>
          )}
          {discountReady && (
            <p className={`${styles.previewRow} ${styles.previewOffer}`}>
              <span>Salon offer</span>
              <span>−{money(price.saving)}</span>
            </p>
          )}
          <p className={styles.previewTotal}>
            <span>Pay at salon</span>
            <span className={styles.previewTotalAmount}>
              {money(discountReady ? price.pay : price.regular)}
            </span>
          </p>
        </div>
      </div>
      {editor.canTest && (
        <div className={styles.previewTest}>
          <h3 className={styles.previewTestTitle}>Test a booking</h3>
          <p className={styles.previewTestLead}>Check if a visit would get this offer.</p>
          <div className={styles.previewTestGrid}>
            <input
              type="date"
              aria-label="Visit date"
              className={shared.field}
              value={visit.date}
              onChange={(e) => setVisit({date: e.target.value})}
            />
            <input
              type="time"
              aria-label="Visit time"
              className={shared.field}
              value={visit.time}
              onChange={(e) => setVisit({time: e.target.value})}
            />
            <select
              aria-label="Visit stylist"
              className={`${shared.field} ${styles.previewTestFull}`}
              value={visit.stylistId}
              onChange={(e) => setVisit({stylistId: e.target.value})}
            >
              {team.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <p
            role="status"
            className={`${styles.previewResult} ${visitProblem ? styles.previewFail : styles.previewPass}`}
          >
            {visitProblem
              ? `No offer. ${visitProblem}`
              : `Offer applies. Customer pays ${money(price.pay)}.`}
          </p>
        </div>
      )}
    </section>
  );
}
