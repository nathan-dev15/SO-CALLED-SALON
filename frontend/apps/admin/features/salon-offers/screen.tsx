import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {SALON_OFFERS} from './query';
import {SalonOffersView} from './salon-offers';

export const SALON_OFFERS_HEADING = {title: 'Salon offers', lead: 'Review and moderate salon-funded offers.'};

export async function SalonOffersScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(SALON_OFFERS, raw);
  const {result, canWrite} = await getList('salon-offers', SALON_OFFERS, query);
  return (
    <ListPage {...SALON_OFFERS_HEADING}>
      {result && <SalonOffersView query={query} result={result} canWrite={canWrite} />}
    </ListPage>
  );
}
