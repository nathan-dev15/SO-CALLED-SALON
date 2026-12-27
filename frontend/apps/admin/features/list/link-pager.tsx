import Link from 'next/link';
import styles from './list.module.css';
import {PAGE_SIZES, pageList} from './query';

type Props = {basePath: string; query: Record<string, string>; page: number; per: number; total: number; count: number};

/** Numbered pages as plain links, for a list the server draws. */
export function LinkPager({basePath, query, page, per, total, count}: Props) {
  const pages = Math.max(1, Math.ceil(total / per));
  const first = (page - 1) * per;
  const href = (nextPage: number, nextPer = per) => {
    const params = new URLSearchParams(query);
    if (nextPer !== PAGE_SIZES[0]) params.set('per', String(nextPer));
    if (nextPage > 1) params.set('page', String(nextPage));
    const text = params.toString();
    return text ? `${basePath}?${text}` : basePath;
  };
  const step = (label: string, to: number) =>
    to < 1 || to > pages
      ? <button type="button" className={styles.outline} disabled>{label}</button>
      : <Link className={styles.outline} href={href(to)}>{label}</Link>;

  return (
    <nav className={styles.pager} aria-label="Pages">
      <p>Showing {first + 1}–{first + count} of {total}</p>
      <div className={styles.perPage}>
        Rows per page
        {PAGE_SIZES.map((size) => (
          <Link key={size} href={href(1, size)} className={styles.pageNumber} aria-label={`${size} rows per page`} aria-current={size === per ? 'true' : undefined}>{size}</Link>
        ))}
      </div>
      <div className={styles.pages}>
        {step('Previous', page - 1)}
        {pageList(page, pages).map((item, i) =>
          item === 0
            ? <span key={`gap${i}`} className={styles.gap}>…</span>
            : <Link key={item} href={href(item)} className={styles.pageNumber} aria-label={`Page ${item}`} aria-current={item === page ? 'page' : undefined}>{item}</Link>,
        )}
        {step('Next', page + 1)}
      </div>
    </nav>
  );
}
