import theme from '../calendar/theme.module.css';
import {Chip, ProblemNote, Switch} from './controls';
import {NOTICES} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './panels.module.css';

export function RulesPanel({state}: {state: AvailabilityState}) {
  const {data, stylist, rules, rulesInvalid, canWrite, saving, editRules} = state;
  const offered = (id: string) => !rules.excluded.includes(id);
  return (
    <form noValidate onSubmit={(event) => { event.preventDefault(); state.submitRules(); }}>
      <fieldset className={styles.fields} disabled={!canWrite || saving !== null}>
        <div className={styles.row}>
          <label htmlFor="rule-scheduled" className={styles.label}>Accept scheduled appointments<small>Customers who pick a date and time.</small></label>
          <Switch id="rule-scheduled" checked={rules.accepts} onChange={() => editRules({accepts: !rules.accepts})} />
        </div>
        <div className={styles.group}>
          <p className={styles.label}>Minimum advance notice<small>Applies to new bookings for the same day.</small></p>
          <div role="group" aria-label="Minimum advance notice" className="mt-2.5 flex flex-wrap gap-1.5">
            {NOTICES.map((minutes) => <Chip key={minutes} pressed={rules.notice === minutes} onClick={() => editRules({notice: minutes})}>{minutes ? `${minutes} min` : 'None'}</Chip>)}
          </div>
        </div>
        <div role="group" aria-labelledby="rule-services" className={styles.group}>
          <p id="rule-services" className="mb-2.5 font-bold">Services {stylist.name} can perform</p>
          {data.services.length === 0 && <p className={theme.muted}>No services yet.</p>}
          <div className="grid gap-2 [grid-template-columns:repeat(auto-fit,minmax(230px,1fr))]">
            {data.services.map((service) => (
              <label key={service.id} className={styles.service} data-on={offered(service.id)}>
                <input
                  type="checkbox"
                  checked={offered(service.id)}
                  onChange={() => editRules({excluded: offered(service.id) ? [...rules.excluded, service.id] : rules.excluded.filter((id) => id !== service.id)})}
                />
                <span className="flex-1 font-[650]">{service.name}</span>
                <span className={`text-[13px] ${theme.muted}`}>{service.minutes} min</span>
              </label>
            ))}
          </div>
        </div>
        {rulesInvalid && <div className="mt-3.5"><ProblemNote message={rulesInvalid} /></div>}
        {state.problem?.scope === 'rules' && <div className="mt-3.5"><ProblemNote {...state.problem} /></div>}
        <div className={`${styles.row} ${styles.phoneRow} mt-4`}>
          <label htmlFor="stylists-edit-phone" className={styles.label}>Stylists can edit their own<small>Applies to every stylist, straight away.</small></label>
          <Switch id="stylists-edit-phone" checked={data.stylistsCanEdit} disabled={!state.ready || state.switching || state.unsure} onChange={state.toggleStylistsCanEdit} />
        </div>
        {canWrite && (
          <div className={`${styles.footer} flex flex-wrap items-center justify-between gap-3`}>
            <span className={theme.muted}>Confirmed appointments stay as they are.</span>
            <button type="submit" className={styles.primary} disabled={!state.canSaveRules}>{saving === 'rules' ? 'Saving…' : 'Save booking rules'}</button>
          </div>
        )}
      </fieldset>
    </form>
  );
}
