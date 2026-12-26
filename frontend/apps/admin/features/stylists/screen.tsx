import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {STYLISTS} from './query';
import {StylistsView} from './stylists';

export const STYLISTS_HEADING = {title: 'Stylists', lead: 'Every stylist across your salons.'};

export async function StylistsScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(STYLISTS, raw);
  const {result} = await getList('stylists', STYLISTS, query);
  return (
    <ListPage {...STYLISTS_HEADING}>
      {result && <StylistsView query={query} result={result} />}
    </ListPage>
  );
}
