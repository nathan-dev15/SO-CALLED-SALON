import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {REVIEWS} from './query';
import {ReviewsView} from './reviews';

export const REVIEWS_HEADING = {title: 'Review moderation', lead: 'Hide or restore customer reviews.'};

export async function ReviewsScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(REVIEWS, raw);
  const {result, canWrite} = await getList('reviews', REVIEWS, query);
  return (
    <ListPage {...REVIEWS_HEADING}>
      {result && <ReviewsView query={query} result={result} canWrite={canWrite} />}
    </ListPage>
  );
}
