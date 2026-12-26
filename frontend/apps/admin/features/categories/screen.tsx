import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {AddCategory, CategoriesView} from './categories';
import {CATEGORIES} from './query';

export const CATEGORIES_HEADING = {title: 'Service categories', lead: 'The categories every salon files its services under.'};

export async function CategoriesScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(CATEGORIES, raw);
  const {result, canWrite} = await getList('categories', CATEGORIES, query);
  return (
    <ListPage {...CATEGORIES_HEADING} action={canWrite && <AddCategory />}>
      {result && <CategoriesView query={query} result={result} canWrite={canWrite} />}
    </ListPage>
  );
}
