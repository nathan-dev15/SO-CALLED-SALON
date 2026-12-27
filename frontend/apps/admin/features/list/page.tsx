import type {ReactNode} from 'react';
import {ListHeading} from '@salon/ui/heading';
import styles from '@salon/ui/list.module.css';

/** The frame of a management list: heading, then the list or why it cannot be shown. */
export function ListPage({title, lead, action, children}: {title: string; lead: string; action?: ReactNode; children: ReactNode | null}) {
  return (
    <main className={styles.page}>
      <ListHeading title={title} lead={lead} action={action} />
      {children ?? <p role="alert" className={`${styles.card} ${styles.error}`}>Service unavailable or invalid response. No live data displayed.</p>}
    </main>
  );
}
