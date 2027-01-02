import {Chip} from '../availability/controls';
import {headline, hoursText, money, shortDay} from './rules';
import type {Step} from './types';
import type {OfferEditorState} from './useOffers';
import shared from './offers-page.module.css';
import styles from './offer-editor.module.css';

export function NameStep({stylist, editor}: {stylist: string; editor: OfferEditorState}) {
  const {draft, price, change} = editor;
  const ideas = [
    `${headline(draft)} ${price.services.length > 1 ? 'package' : price.names}`,
    editor.windowMinutes <= 300 ? 'Happy Hours' : 'New Year Special',
  ];
  const recap: {label: string; text: string; step: Step}[] = [
    {label: 'Services', text: price.names, step: 1},
    {label: 'Discount', text: `${headline(draft)} · ${money(price.regular)} becomes ${money(price.pay)}`, step: 2},
    {label: 'Dates', text: `${shortDay(draft.start)} – ${shortDay(draft.end)}`, step: 3},
    {label: 'Hours', text: hoursText(draft), step: 3},
    {label: 'Stylist', text: stylist, step: 3},
  ];
  return (
    <>
      <label htmlFor="offer-name" className={styles.nameLabel}>Offer name</label>
      <input
        id="offer-name"
        maxLength={60}
        placeholder="Such as Fresh Cut Special"
        className={`${shared.field} ${styles.nameInput}`}
        value={draft.name}
        onChange={(e) => change({name: e.target.value})}
      />
      <div role="group" aria-label="Name ideas" className={styles.chips}>
        {ideas.map((name) => (
          <Chip key={name} pressed={draft.name === name} onClick={() => change({name})}>
            {name}
          </Chip>
        ))}
      </div>
      <dl className={styles.recapList}>
        {recap.map(({label, text, step}) => (
          <div key={label} className={styles.recap}>
            <dt>{label}</dt>
            <dd>{text}</dd>
            <dd className={styles.recapAction}>
              <button
                type="button"
                className={styles.recapBtn}
                aria-label={`Change ${label.toLowerCase()}`}
                onClick={() => editor.goTo(step)}
              >
                Change
              </button>
            </dd>
          </div>
        ))}
      </dl>
      {editor.rivalNote && (
        <p className={styles.rival}>
          <strong>Good to know.</strong> {editor.rivalNote}
        </p>
      )}
    </>
  );
}
