import {ListPage} from '../list/page';
import {authorize, readModule} from '../management/repository';
import {RewardsView} from './view';

export async function RewardsScreen() {
  const {mod, session} = await authorize('SUPER_ADMIN', 'rewards');
  const canWrite = session.permissions.includes(mod.writePermission);
  const data = await readModule('SUPER_ADMIN', 'rewards');
  return (
    <ListPage title="Reward policy" lead="Manage the joining reward and redemption limits.">
      {data && <RewardsView rows={data.rows} canWrite={canWrite} />}
    </ListPage>
  );
}
