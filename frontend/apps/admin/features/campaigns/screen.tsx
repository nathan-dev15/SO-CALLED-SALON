import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {CampaignsView} from './campaigns';
import {CAMPAIGNS} from './query';

export const CAMPAIGNS_HEADING = {title: 'Growth & campaigns', lead: 'Approved commercial features. Draft configurations only during pilot.'};

export async function CampaignsScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(CAMPAIGNS, raw);
  // The referral settings are shown whatever the list is searched or filtered by.
  const [list, referral] = await Promise.all([
    getList('campaigns', CAMPAIGNS, query),
    getList('campaigns', CAMPAIGNS, parseList(CAMPAIGNS, {kind: 'referral'})),
  ]);
  return (
    <ListPage {...CAMPAIGNS_HEADING}>
      {list.result && referral.result && (
        <CampaignsView query={query} result={list.result} referral={referral.result.rows[0] ?? null} canWrite={list.canWrite} />
      )}
    </ListPage>
  );
}
