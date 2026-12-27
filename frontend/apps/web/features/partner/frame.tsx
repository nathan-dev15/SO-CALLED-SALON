import type {ReactNode} from 'react';
import {ListHeading} from '@salon/ui/heading';
import styles from '@salon/ui/list.module.css';
import {SuspendedBanner} from '../account/suspended-banner';

/** The frame of an owner screen: the suspended notice, the heading and the screen. The menu is the layout's. */
export function PartnerFrame({title, lead, action, suspended, children}: {title: string; lead: string; action?: ReactNode; suspended: boolean; children: ReactNode}) {
  return (
    <main className={styles.page}>
      {suspended && <SuspendedBanner />}
      <ListHeading title={title} lead={lead} action={action} />
      {children}
    </main>
  );
}
