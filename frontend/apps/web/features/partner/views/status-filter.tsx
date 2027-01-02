import Link from 'next/link';
import type {RecordRow} from '@salon/ui';
import {STATUSES} from './stylists';
import styles from './status-filter.module.css';

export function StatusFilter({allRows, status, slug}: {allRows: RecordRow[]; status: string; slug: string}) {
  const active = STATUSES.some(s => s.key === status) ? status : '';
  return (
    <nav role="group" aria-label="Status filter" className={styles.chips}>
      {STATUSES.map(s => {
        const count = s.key === '' ? allRows.length : allRows.filter(r => r.values.status === s.key).length;
        const isCurrent = s.key === active;
        return (
          <Link key={s.key} className={`ui-chip${isCurrent ? ' ui-chip-active' : ''}`} href={s.key ? `/partner/${slug}?status=${s.key}` : `/partner/${slug}`}>
            {s.label} ({count})
          </Link>
        );
      })}
    </nav>
  );
}
