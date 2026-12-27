import {money, type RecordRow} from '@salon/ui';
import {Drafts} from '../rewards/drafts';
import {VersionForm, type NumberField} from '../rewards/version-form';
import shared from '../rewards/versions.module.css';
import {activatePlan, deletePlan, savePlan} from './actions';
import styles from './memberships.module.css';

const FIELDS: readonly NumberField[] = [
  {name: 'price', label: 'Price (INR)', min: '0', step: '0.01'},
  {name: 'credit_value', label: 'Credit value (INR)', min: '0', step: '0.01'},
  {name: 'duration_months', label: 'Duration (months)', min: '1', max: '120', step: '1'},
];

const rupees = (value: unknown) => money(Number(value));
const months = (row: RecordRow) => Number(row.values.duration_months);
const term = (count: number) => `${count} ${count === 1 ? 'month' : 'months'}`;
const summary = (row: RecordRow) => `${rupees(row.values.price)} for ${term(months(row))} · ${rupees(row.values.credit_value)} credits`;

export function MembershipsView({rows, canWrite}: {rows: RecordRow[]; canWrite: boolean}) {
  const active = rows.find((row) => row.values.status === 'active');
  const drafts = rows.filter((row) => row.values.status === 'draft').map((row) => ({row, summary: summary(row)}));
  const annual = !active || months(active) === 12;
  const name = annual ? 'Annual pass' : 'Membership pass';
  return (
    <>
      <div className={styles.top}>
        <section className={styles.pass} aria-label={name}>
          <h2>{name}</h2>
          {active ? (
            <>
              <p className={styles.price}>{rupees(active.values.price)} / {annual ? 'year' : term(months(active))}</p>
              <p className={styles.credits}>{rupees(active.values.credit_value)} credits</p>
            </>
          ) : (
            <p className={styles.credits}>No active plan.</p>
          )}
          <p className={styles.disabled}>Purchases disabled during MVP.</p>
        </section>
        {canWrite && (
          <section className={shared.card} aria-label="Plan configuration">
            <h2>Plan configuration</h2>
            <VersionForm key={active?.id} label="Plan configuration" fields={FIELDS} values={active?.values} save={savePlan.bind(null, undefined)} submitLabel="Save plan draft" />
          </section>
        )}
      </div>

      <Drafts title="Plan drafts" replaces="plan" drafts={drafts} fields={FIELDS} actions={{save: savePlan, activate: activatePlan, remove: deletePlan}} canWrite={canWrite} />
    </>
  );
}
