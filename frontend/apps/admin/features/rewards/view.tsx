import {money, type RecordRow} from '@salon/ui';
import {activatePolicy, deletePolicy, savePolicy} from './actions';
import {Drafts} from './drafts';
import {VersionForm, type NumberField} from './version-form';
import shared from './versions.module.css';
import styles from './rewards.module.css';

const FIELDS: readonly NumberField[] = [
  {name: 'joining_points', label: 'Joining points', min: '0', max: '1000000', step: '1'},
  {name: 'max_redemption', label: 'Maximum redemption', min: '0', max: '1000000', step: '1'},
  {name: 'point_value', label: 'Point value (INR)', min: '0.01', step: '0.01'},
  {name: 'validity_days', label: 'Validity after redemption enabled (days)', min: '1', max: '36500', step: '1'},
];

const points = (value: unknown) => `${value} ${Number(value) === 1 ? 'point' : 'points'}`;
const summary = ({values}: RecordRow) =>
  `${values.joining_points} joining points · at most ${values.max_redemption} per booking · ${money(Number(values.point_value))} per point · valid ${values.validity_days} days`;

export function RewardsView({rows, canWrite}: {rows: RecordRow[]; canWrite: boolean}) {
  const active = rows.find((row) => row.values.status === 'active');
  const drafts = rows.filter((row) => row.values.status === 'draft').map((row) => ({row, summary: summary(row)}));
  return (
    <>
      {active ? (
        <div className={styles.cards}>
          <section className={`${styles.stat} ${styles.highlight}`} aria-label="Welcome bonus">
            <h2>Welcome bonus</h2>
            <p className={styles.number}>{points(active.values.joining_points)}</p>
            <p>One grant per verified customer.</p>
          </section>
          <section className={styles.stat} aria-label="Redemption limit">
            <h2>Redemption limit</h2>
            <p className={styles.number}>{points(active.values.max_redemption)}</p>
            <p>Per eligible paid booking. No cash withdrawal.</p>
          </section>
        </div>
      ) : (
        <p className={shared.card}>No active policy.</p>
      )}
      <p className={shared.muted}>This page stores the policy only. No points are granted or redeemed yet.</p>

      {canWrite && (
        <section className={shared.card} aria-label="Policy configuration">
          <h2>Policy configuration</h2>
          <VersionForm key={active?.id} label="Policy configuration" fields={FIELDS} values={active?.values} save={savePolicy.bind(null, undefined)} submitLabel="Save policy draft" />
          <p className={shared.muted}>Existing grants keep their original policy version.</p>
        </section>
      )}

      <Drafts title="Policy drafts" replaces="policy" drafts={drafts} fields={FIELDS} actions={{save: savePolicy, activate: activatePolicy, remove: deletePolicy}} canWrite={canWrite} />
    </>
  );
}
