import {getList} from '../list/get-list';
import listStyles from '@salon/ui/list.module.css';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {CategoryDialog} from './category-dialog';
import {TenantCategoriesView} from './categories';
import {TENANT_CATEGORIES} from './query';

export async function TenantCategoriesScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(TENANT_CATEGORIES, raw);
  const {result, canWrite} = await getList('tenant-categories', TENANT_CATEGORIES, query);
  return (
    <ListPage title="Tenant categories" lead="Business types you can choose when adding a tenant." action={canWrite && result && <CategoryDialog className={listStyles.add} />}>
      {result && <TenantCategoriesView query={query} result={result} canWrite={canWrite} />}
    </ListPage>
  );
}
