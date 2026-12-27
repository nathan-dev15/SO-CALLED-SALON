import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {CreateOffer, OffersView} from './offers';
import {OFFERS} from './query';

export const OFFERS_HEADING = {title: 'Offers & promotions', lead: 'Create and manage platform-funded campaigns.'};

export async function OffersScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(OFFERS, raw);
  const {result, canWrite} = await getList('offers', OFFERS, query);
  return (
    <ListPage {...OFFERS_HEADING} action={canWrite && <CreateOffer />}>
      {result && <OffersView query={query} result={result} canWrite={canWrite} />}
    </ListPage>
  );
}
