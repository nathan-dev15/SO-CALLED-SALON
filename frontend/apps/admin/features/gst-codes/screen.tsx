import {ListPage} from '../list/page';
import {AddGstCode, GstCodesView} from './gst-codes';
import {readGstCodes} from './query';

export async function GstCodesScreen(_props: {query: Record<string, string | string[] | undefined>}) {
  const {data, canWrite} = await readGstCodes();
  return (
    <ListPage
      title="GST codes"
      lead="The GST service codes a category can carry. Configuration only — no GST is calculated or charged."
      action={canWrite && data && <AddGstCode />}
    >
      {data && <GstCodesView codes={data} canWrite={canWrite} />}
    </ListPage>
  );
}
