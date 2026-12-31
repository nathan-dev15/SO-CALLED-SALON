import theme from '../calendar/theme.module.css';
import {Chip, ProblemNote, Switch} from './controls';
import {shortDate} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './panels.module.css';

const NAMES: Record<string, string> = {1: '1 week', 2: '2 weeks', 3: '3 weeks', 4: '1 month', null: '60 days'};

/**
 * Settings of the whole salon, apart from the chosen stylist's rules. The dates shown are the
 * server's: the browser's clock is never used to work them out.
 */
export function SalonSettings({state}: {state: AvailabilityState}) {
  const {data, canWrite, ready, unsure, salonSaving, chosenWeeks, chosenWindow, windowDirty} = state;
  const busy = salonSaving !== null;
  return (
    <section aria-labelledby="salon-settings" className="mt-6 border-t border-[var(--color-line)] pt-4">
      <h3 id="salon-settings" className="font-[750]">For the whole salon</h3>
      <form noValidate onSubmit={(event) => { event.preventDefault(); state.saveWindow(); }}>
        <fieldset className={styles.fields} disabled={!canWrite || busy}>
          <p className={`${styles.label} mt-3`}>How far ahead can customers book?<small>New dates open every Monday.</small></p>
          <div role="group" aria-label="How far ahead can customers book?" className="mt-2.5 flex flex-wrap gap-1.5">
            {data.advanceBooking.choices.map(({weeks}) => <Chip key={String(weeks)} pressed={chosenWeeks === weeks} onClick={() => state.pickWeeks(weeks)}>{NAMES[String(weeks)]}</Chip>)}
          </div>
          {chosenWindow && (
            <p className={`mt-2.5 ${theme.muted}`}>
              Open now until {shortDate(chosenWindow.openUntil)}.
              {chosenWeeks !== null && chosenWindow.nextOpening && ` Next dates open ${shortDate(chosenWindow.nextOpening)}.`}
            </p>
          )}
          {chosenWeeks === 1 && <p className={`${styles.note} mt-2`}>With 1 week, customers can book only up to Sunday: by Sunday only that day is left.</p>}
          {state.problem?.scope === 'window' && <div className="mt-3"><ProblemNote {...state.problem} /></div>}
          {canWrite && (
            <button type="submit" className={`${styles.primary} mt-3`} disabled={!windowDirty || !ready || unsure}>
              {salonSaving === 'window' ? 'Saving…' : 'Save booking window'}
            </button>
          )}
        </fieldset>
      </form>
      <div className={`${styles.row} ${styles.phoneRow} mt-4`}>
        <label htmlFor="stylists-edit-phone" className={styles.label}>Stylists can edit their own<small>Applies to every stylist, straight away.</small></label>
        <Switch id="stylists-edit-phone" checked={data.stylistsCanEdit} disabled={!canWrite || !ready || busy || unsure} onChange={state.toggleStylistsCanEdit} />
      </div>
    </section>
  );
}
