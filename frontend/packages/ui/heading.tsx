import type {ReactNode} from 'react';
import styles from './list.module.css';

export function ListHeading({title, lead, action}: {title: string; lead: string; action?: ReactNode}) {
  return (
    <div className={styles.heading}>
      <div>
        <h1 className={styles.title}>{title}</h1>
        <p className={styles.lead}>{lead}</p>
      </div>
      {action}
    </div>
  );
}
