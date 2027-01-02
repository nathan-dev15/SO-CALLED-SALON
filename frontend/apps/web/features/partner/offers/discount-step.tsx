import {Chip} from '../availability/controls';
import {money} from './rules';
import type {OfferKind} from './types';
import type {OfferEditorState} from './useOffers';
import styles from './offer-editor.module.css';

const KINDS: {id: OfferKind; name: string; note: string; label: string}[] = [
  {id: 'percent', name: 'Percentage off', note: 'Such as 20% off', label: 'Percentage off'},
  {id: 'amount', name: 'Amount off', note: 'Such as ₹50 off', label: 'Amount off'},
  {id: 'set-price', name: 'Set price', note: 'Good for a package', label: 'Offer price'},
];

function quickValues(kind: OfferKind, regular: number) {
  if (kind === 'percent') return [10, 15, 20, 25, 30];
  if (kind === 'amount') return [20, 50, 100].filter((n) => n < regular);
  return [0.9, 0.8, 0.7]
    .map((part) => Math.floor((regular * part) / 10) * 10 - 1)
    .filter((n) => n > 0);
}

export function DiscountStep({editor}: {editor: OfferEditorState}) {
  const {draft, price, change} = editor;
  const {kind, value} = draft;
  return (
    <>
      <div role="group" aria-label="Discount type" className={styles.kinds}>
        {KINDS.map((k) => (
          <button
            key={k.id}
            type="button"
            aria-pressed={k.id === kind}
            onClick={() => k.id !== kind && change({kind: k.id, value: null})}
          >
            {k.name}
            <small className={styles.kindNote}>{k.note}</small>
          </button>
        ))}
      </div>
      <label htmlFor="offer-value" className={styles.amountLabel}>
        {KINDS.find((k) => k.id === kind)?.label}
      </label>
      <div className={styles.amount}>
        {kind !== 'percent' && <span aria-hidden="true">₹</span>}
        <input
          id="offer-value"
          type="number"
          inputMode="decimal"
          min={1}
          step="any"
          value={value ?? ''}
          onChange={(e) => change({value: e.target.value === '' ? null : Number(e.target.value)})}
        />
        {kind === 'percent' && <span aria-hidden="true">%</span>}
      </div>
      <div role="group" aria-label="Quick amounts" className={styles.chips}>
        {quickValues(kind, price.regular).map((n) => (
          <Chip key={n} pressed={value === n} onClick={() => change({value: n})}>
            {kind === 'percent' ? `${n}%` : money(n)}
          </Chip>
        ))}
      </div>
      {editor.discountReady && (
        <>
          <div aria-hidden="true" className={styles.split}>
            <span data-pct={Math.round((price.pay / price.regular) * 100 / 5) * 5} />
            <span />
          </div>
          <div className={styles.splitSummary}>
            <p>
              <strong className={styles.splitValue}>{money(price.pay)}</strong>
              <span className={styles.splitLabel}>Customer pays</span>
            </p>
            <p className={styles.splitRight}>
              <strong className={styles.splitValue}>{money(price.saving)}</strong>
              <span className={styles.splitLabel}>Your salon gives up</span>
            </p>
          </div>
        </>
      )}
    </>
  );
}
