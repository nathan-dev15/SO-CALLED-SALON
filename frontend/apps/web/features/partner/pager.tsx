import Link from 'next/link';
import styles from './pager.module.css';

export function Pager({page, hasNext, prevHref, nextHref}: {page: number; hasNext: boolean; prevHref?: string; nextHref?: string}) {
  return (
    <nav aria-label="Pagination" className={styles.pager}>
      {prevHref
        ? <Link className="ui-btn ui-btn-outline" href={prevHref}>Previous</Link>
        : <span className={`ui-btn ui-btn-outline ${styles.disabled}`} aria-disabled="true">Previous</span>}
      <span className={styles.text}>Page {page}</span>
      {hasNext && nextHref
        ? <Link className="ui-btn ui-btn-outline" href={nextHref}>Next</Link>
        : <span className={`ui-btn ui-btn-outline ${styles.disabled}`} aria-disabled="true">Next</span>}
    </nav>
  );
}
