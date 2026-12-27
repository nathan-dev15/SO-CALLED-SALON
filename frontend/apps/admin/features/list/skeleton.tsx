import {ListHeading} from '@salon/ui/heading';
import styles from '@salon/ui/list.module.css';

/** Shown on first open and when coming from another screen. Sizes match the real list, so nothing moves. */
export function ListSkeleton({title, lead}: {title: string; lead: string}) {
  return (
    <main className={styles.page} aria-busy="true">
      <ListHeading title={title} lead={lead} />
      <div className={styles.card}>
        <div className={styles.toolbar}>
          <div className={`${styles.bone} ${styles.boneSearch}`} />
          <div className={`${styles.bone} ${styles.boneFilter}`} />
        </div>
      </div>
      <div className={styles.summary}>
        <p className={styles.count} role="status">Loading…</p>
      </div>
      <div className={styles.tableCard} aria-hidden="true">
        <div className={styles.boneHead} />
        {Array.from({length: 10}, (_, i) => (
          <div key={i} className={styles.boneRow}>
            <div>
              <div className={`${styles.bone} ${styles.boneName}`} />
              <div className={`${styles.bone} ${styles.boneSub}`} />
            </div>
            <div className={`${styles.bone} ${styles.boneEmail}`} />
            <div className={`${styles.bone} ${styles.bonePlan}`} />
            <div className={`${styles.bone} ${styles.bonePill}`} />
            <div className={`${styles.bone} ${styles.boneId}`} />
            <div className={`${styles.bone} ${styles.boneActions}`} />
          </div>
        ))}
      </div>
    </main>
  );
}
