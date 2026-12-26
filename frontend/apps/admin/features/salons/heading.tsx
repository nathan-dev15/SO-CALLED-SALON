import Link from 'next/link';
import {NEW_SALON} from './query';
import styles from './tenants.module.css';

export function TenantsHeading({canWrite = false}: {canWrite?: boolean}) {
  return (
    <div className={styles.heading}>
      <div>
        <h1 className={styles.title}>Manage tenants</h1>
        <p className={styles.lead}>Shop address, owner access, subscriptions and salon activity.</p>
      </div>
      {canWrite && <Link href={NEW_SALON} className={styles.add}><span aria-hidden="true">+</span> Add tenant</Link>}
    </div>
  );
}
