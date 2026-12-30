import {cssTones} from './tones';
import type {AvailabilityState} from './useAvailability';
import styles from './stylist-bar.module.css';

export function StylistBar({state}: {state: AvailabilityState}) {
  const {data, stylist, team, branches, branchId, move, pickBranch, saving} = state;
  return (
    <fieldset className={styles.bar} disabled={saving !== null}>
      {branches.length > 0 && (
        <select aria-label="Branch" className={styles.select} value={branchId} onChange={(e) => pickBranch(e.target.value)}>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name} branch</option>)}
        </select>
      )}
      <select aria-label="Stylist" className={`${styles.select} ${styles.phone}`} value={stylist.id} onChange={(e) => move({stylistId: e.target.value})}>
        {team.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>
      <div role="group" aria-label="Stylist" className={styles.people}>
        {team.map((s) => (
          <button key={s.id} type="button" className={styles.person} aria-pressed={s.id === stylist.id} onClick={() => move({stylistId: s.id})}>
            <span aria-hidden="true" className={cssTones(data.stylists.indexOf(s))}>{s.name[0]}</span>{s.name}
          </button>
        ))}
      </div>
    </fieldset>
  );
}
