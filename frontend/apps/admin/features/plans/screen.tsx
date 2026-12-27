import {ListPage} from '../list/page';
import listStyles from '@salon/ui/list.module.css';
import {authorize, readModule} from '../management/repository';
import {PlanDialog} from './plan-dialog';
import {PlansView} from './plans-view';

export const PLANS_HEADING = {title: 'Subscription plans', lead: 'Manage subscription pricing.'};

export async function PlansScreen() {
  const {mod, session} = await authorize('SUPER_ADMIN', 'plans');
  const canWrite = session.permissions.includes(mod.writePermission);
  const data = await readModule('SUPER_ADMIN', 'plans', {include_inactive: 'true'});
  return (
    <ListPage {...PLANS_HEADING} action={canWrite && data && <PlanDialog label="Add plan" className={listStyles.add} />}>
      {data && <PlansView rows={data.rows} canWrite={canWrite} />}
    </ListPage>
  );
}
