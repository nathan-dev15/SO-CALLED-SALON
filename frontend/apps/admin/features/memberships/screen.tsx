import {ListPage} from '../list/page';
import {authorize, readModule} from '../management/repository';
import {MembershipsView} from './view';

export async function MembershipsScreen() {
  const {mod, session} = await authorize('SUPER_ADMIN', 'memberships');
  const canWrite = session.permissions.includes(mod.writePermission);
  const data = await readModule('SUPER_ADMIN', 'memberships');
  return (
    <ListPage title="Customer memberships" lead="Configure the annual platform fee credit pass.">
      {data && <MembershipsView rows={data.rows} canWrite={canWrite} />}
    </ListPage>
  );
}
