import {ListPage} from '../list/page';
import listStyles from '@salon/ui/list.module.css';
import {FeesView} from './fees-view';
import {readPolicy} from './read';
import {SlabDialog} from './slab-dialog';

export async function FeesScreen(_props: {query: Record<string, string | string[] | undefined>}) {
  const {data, canWrite} = await readPolicy();
  return (
    <ListPage title="Platform fees" lead="Manage the versioned fee slab policy." action={canWrite && data && <SlabDialog className={listStyles.add} />}>
      {data && <FeesView slabs={data.rows} waiver={data.launch_waiver} canWrite={canWrite} />}
    </ListPage>
  );
}
