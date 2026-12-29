import {z} from 'zod';
import {backend} from '../../lib/backend';
import {getList} from '../list/get-list';
import {ListPage} from '../list/page';
import {parseList, type RawSearchParams} from '../list/query';
import {authorize} from '../management/repository';
import {AddCategory, CategoriesView} from './categories';
import {CATEGORIES, type GstOption} from './query';

export const CATEGORIES_HEADING = {title: 'Service categories', lead: 'The categories every salon files its services under.'};

const optionSchema = z.object({
  rows: z.array(z.object({id: z.string().min(1), values: z.object({code: z.string(), name: z.string()})})),
});

/** The active `salon_service` GST codes the category form offers. Best-effort: an empty list on any failure,
    so the categories screen still works when the codes cannot be read. */
async function readGstOptions(): Promise<GstOption[]> {
  try {
    const {mod, token} = await authorize('SUPER_ADMIN', 'gst-codes');
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, {used_for: 'salon_service', active: 'true'});
    if (!response.ok) return [];
    const parsed = optionSchema.safeParse(await response.json());
    return parsed.success ? parsed.data.rows.map((option) => ({id: option.id, code: option.values.code, name: option.values.name})) : [];
  } catch {
    return [];
  }
}

export async function CategoriesScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseList(CATEGORIES, raw);
  const {result, canWrite} = await getList('categories', CATEGORIES, query);
  const gstCodes = canWrite ? await readGstOptions() : [];
  return (
    <ListPage {...CATEGORIES_HEADING} action={canWrite && <AddCategory gstCodes={gstCodes} />}>
      {result && <CategoriesView query={query} result={result} canWrite={canWrite} gstCodes={gstCodes} />}
    </ListPage>
  );
}
