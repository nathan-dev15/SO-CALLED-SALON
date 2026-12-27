import Link from 'next/link';
import {istDateTime} from '@salon/ui';
import {LinkPager} from '../list/link-pager';
import {PAGE_SIZES} from '../list/query';
import {MarkRead} from './mark-read';
import type {Inbox, InboxQuery, Notification} from './read';
import styles from './notifications.module.css';

const BASE = '/dashboard/notifications';
const STATES = [['', 'All'], ['unread', 'Unread'], ['read', 'Read']] as const;
const CATEGORIES = [['', 'Everything'], ['salons', 'Salons'], ['reviews', 'Reviews']] as const;
const NAMES = {salons: 'Salons', reviews: 'Reviews'};

const kept = (query: Partial<InboxQuery>): Record<string, string> => {
  const result: Record<string, string> = {};
  if (query.state) result.state = query.state;
  if (query.category) result.category = query.category;
  if (query.per && query.per !== PAGE_SIZES[0]) result.per = String(query.per);
  return result;
};
const href = (query: Partial<InboxQuery>) => {
  const text = new URLSearchParams(kept(query)).toString();
  return text ? `${BASE}?${text}` : BASE;
};

export function InboxView({data, query, canWrite}: {data: Inbox; query: InboxQuery; canWrite: boolean}) {
  return (
    <section className={styles.inbox} aria-labelledby="inbox-title">
      <div className={styles.head}>
        <div>
          <h2 id="inbox-title">Your inbox</h2>
          <p>{data.unread} unread · {data.all_total} total</p>
        </div>
        {canWrite && <MarkRead className={styles.button} disabled={data.unread === 0} label="Mark all as read" />}
      </div>
      <div className={styles.filters}>
        <nav className={styles.tabs} aria-label="Read status">
          {STATES.map(([state, label]) => (
            <Link key={label} href={href({...query, state})} aria-current={query.state === state ? 'true' : undefined}>
              {label}{state === 'unread' ? ` (${data.unread})` : ''}
            </Link>
          ))}
        </nav>
        <nav className={styles.tabs} aria-label="Category">
          {CATEGORIES.map(([category, label]) => (
            <Link key={label} href={href({...query, category})} aria-current={query.category === category ? 'true' : undefined}>{label}</Link>
          ))}
        </nav>
      </div>
      {data.rows.length === 0 ? (
        <div className={styles.empty}>
          <h3>{query.state === 'unread' ? 'You’re all caught up' : 'No notifications here'}</h3>
          <p>Salon sign-ups, approvals and new reviews appear here.</p>
        </div>
      ) : (
        <ul className={styles.list}>{data.rows.map((item) => <Item key={item.id} item={item} canWrite={canWrite} />)}</ul>
      )}
      {data.total > 0 && <LinkPager basePath={BASE} query={kept(query)} page={query.page} per={query.per} total={data.total} count={data.rows.length} />}
    </section>
  );
}

function Item({item, canWrite}: {item: Notification; canWrite: boolean}) {
  const {title, body, category, at, read, href: link} = item.values;
  return (
    <li className={styles.item} data-unread={!read}>
      <div className={styles.meta}><span>{NAMES[category]}</span><time dateTime={at}>{istDateTime(at)}</time></div>
      <h3>{!read && <span className={styles.dot} role="img" aria-label="Unread" />}{title}</h3>
      <p>{body}</p>
      <div className={styles.links}>
        <Link href={link}>View details <span aria-hidden="true">→</span></Link>
        {canWrite && !read && <MarkRead id={item.id} className={styles.quiet} label="Mark as read" name={`Mark as read: ${title}, ${body}`} />}
      </div>
    </li>
  );
}
