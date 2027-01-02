import {Chip} from '../availability/controls';
import {addDays} from './rules';
import type {OfferEditorState} from './useOffers';
import shared from './offers-page.module.css';
import styles from './offer-editor.module.css';

const LENGTHS = [
  {name: '1 week', days: 6},
  {name: '2 weeks', days: 13},
  {name: '30 days', days: 30},
];
const HOURS = [
  {name: 'All day', from: '09:00', until: '20:00'},
  {name: 'Morning', from: '09:00', until: '13:00'},
  {name: 'Afternoon', from: '14:00', until: '17:00'},
  {name: 'Evening', from: '17:00', until: '20:00'},
];

export function WhenStep({
  team,
  today,
  editor,
}: {
  team: {id: string; name: string}[];
  today: string;
  editor: OfferEditorState;
}) {
  const {draft, change, warning} = editor;
  return (
    <>
      <div className={styles.pair}>
        <label>
          First day
          <input
            type="date"
            className={shared.field}
            value={draft.start}
            onChange={(e) =>
              change({
                start: e.target.value,
                end: draft.end < e.target.value ? e.target.value : draft.end,
              })
            }
          />
        </label>
        <label>
          Last day
          <input
            type="date"
            className={shared.field}
            value={draft.end}
            onChange={(e) => change({end: e.target.value})}
          />
        </label>
      </div>
      <div role="group" aria-label="Offer length" className={styles.chips}>
        {LENGTHS.map(({name, days}) => {
          const end = addDays(draft.start || today, days);
          return (
            <Chip
              key={name}
              pressed={Boolean(draft.start) && draft.end === end}
              onClick={() => change({start: draft.start || today, end})}
            >
              {name}
            </Chip>
          );
        })}
      </div>

      <h3 className={styles.sectionTitle}>Hours of the day</h3>
      <div className={styles.pair}>
        <label>
          From
          <input
            type="time"
            className={shared.field}
            value={draft.from}
            onChange={(e) => change({from: e.target.value})}
          />
        </label>
        <label>
          Until
          <input
            type="time"
            className={shared.field}
            value={draft.until}
            onChange={(e) => change({until: e.target.value})}
          />
        </label>
      </div>
      <div role="group" aria-label="Quick hours" className={styles.chips}>
        {HOURS.map(({name, from, until}) => (
          <Chip
            key={name}
            pressed={draft.from === from && draft.until === until}
            onClick={() => change({from, until})}
          >
            {name}
          </Chip>
        ))}
      </div>

      <h3 className={styles.sectionTitle}>Stylist</h3>
      <div role="group" aria-label="Stylist" className={styles.chips}>
        <Chip pressed={draft.stylistId === null} onClick={() => change({stylistId: null})}>
          Any stylist
        </Chip>
        {team.map((s) => (
          <Chip key={s.id} pressed={draft.stylistId === s.id} onClick={() => change({stylistId: s.id})}>
            {s.name}
          </Chip>
        ))}
      </div>
      <div role="status">{warning && <p className={styles.warning}>{warning}</p>}</div>
    </>
  );
}
