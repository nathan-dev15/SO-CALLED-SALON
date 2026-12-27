import {getList} from '../list/get-list';
import listStyles from '@salon/ui/list.module.css';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {EntryDialog} from './entry-dialog';
import {MenusView} from './menus';
import {MENUS} from './query';

export async function MenusScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(MENUS, raw);
  const {result, canWrite} = await getList('menus', MENUS, query);
  return (
    <ListPage title="Dynamic menus" lead="The menu entries of each portal. A record only: the portals do not read it yet." action={canWrite && result && <EntryDialog className={listStyles.add} />}>
      {result && <MenusView query={query} result={result} canWrite={canWrite} />}
    </ListPage>
  );
}
