import {ListPage} from '../list/page';
import {PAGE_SIZES, type RawSearchParams} from '../list/query';
import {InboxView} from './inbox';
import {readInbox, type InboxQuery} from './read';

const one = (value: string | string[] | undefined) => (typeof value === 'string' ? value : '');

export async function NotificationsScreen({query: raw}: {query: RawSearchParams}) {
  const state = one(raw.state);
  const category = one(raw.category);
  const page = Math.floor(Number(one(raw.page)));
  const size = Number(one(raw.per));
  const query: InboxQuery = {
    state: state === 'unread' || state === 'read' ? state : '',
    category: category === 'salons' || category === 'reviews' ? category : '',
    page: page > 0 ? Math.min(page, 1000) : 1,
    per: PAGE_SIZES.includes(size) ? size : PAGE_SIZES[0]!,
  };
  let {data, canWrite} = await readInbox(query);
  // A page past the end (after marking the last unread one, say) shows the last page instead of nothing.
  if (data && data.total > 0 && data.rows.length === 0) {
    query.page = Math.ceil(data.total / query.per);
    ({data, canWrite} = await readInbox(query));
  }
  return (
    <ListPage title="Notifications" lead="What has happened across your salons.">
      {data && <InboxView data={data} query={query} canWrite={canWrite} />}
    </ListPage>
  );
}
