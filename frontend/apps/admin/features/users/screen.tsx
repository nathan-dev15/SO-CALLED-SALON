import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {USERS} from './query';
import {UsersView} from './users';

export const USERS_HEADING = {title: 'Users', lead: 'Every account on the platform, with its sign-ins and files.'};

export async function UsersScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(USERS, raw);
  const {result} = await getList('users', USERS, query);
  return (
    <ListPage {...USERS_HEADING}>
      {result && <UsersView query={query} result={result} />}
    </ListPage>
  );
}
