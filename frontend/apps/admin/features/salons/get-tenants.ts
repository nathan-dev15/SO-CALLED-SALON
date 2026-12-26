import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';
import {FILTERS, type TenantQuery, type TenantResult} from './query';

const choices = z.array(z.object({value: z.string(), count: z.number().int().nonnegative()}));
const schema = z.object({
  rows: z.array(z.object({id: z.string().min(1), values: z.record(z.string(), z.union([z.string(), z.number(), z.boolean(), z.null()]))})),
  total: z.number().int().nonnegative(),
  all_total: z.number().int().nonnegative(),
  options: z.record(z.string(), choices),
});

/** The API's cursor is the row offset. */
const cursorAt = (offset: number) => Buffer.from(String(offset)).toString('base64url');

function params(query: TenantQuery, page: number) {
  const result: Record<string, string | string[]> = {limit: String(query.per), sort: query.sort};
  if (page > 1) result.cursor = cursorAt((page - 1) * query.per);
  if (query.search) result.search = query.search;
  if (query.desc) result.desc = 'true';
  for (const {key, multi} of FILTERS) {
    if (query[key].length) result[key] = multi ? query[key] : query[key][0]!;
  }
  return result;
}

/** One page of salons for a platform admin, and whether this admin may change them. `result` is null when the
    backend cannot be read. The session and permission are checked here, on the server, and again by the API. */
export async function getTenants(query: TenantQuery): Promise<{result: TenantResult | null; canWrite: boolean}> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'tenants');
  const canWrite = session.permissions.includes(mod.writePermission);
  const read = async (page: number) => {
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, params(query, page));
    return response.ok ? schema.parse(await response.json()) : null;
  };
  try {
    let page = query.page;
    let data = await read(page);
    // A page past the end (salons removed, or an old address) shows the last page instead of nothing.
    if (data && data.total > 0 && data.rows.length === 0 && page > 1) {
      page = Math.ceil(data.total / query.per);
      data = await read(page);
    }
    if (!data) return {result: null, canWrite};
    const {rows, total, all_total: all, options} = data;
    return {result: {rows, total, all, page, options}, canWrite};
  } catch {
    return {result: null, canWrite};
  }
}
