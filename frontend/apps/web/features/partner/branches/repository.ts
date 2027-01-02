import 'server-only';
import {z} from 'zod';
import {backend} from '../../../lib/backend';
import {PAGE_SIZE, listSchema, type Branch, type BranchPage, type Filters} from './model';

const ENDPOINT = 'TENANT_ADMIN_BRANCHES_PATH';
const bearer = (token: string) => ({Authorization: `Bearer ${token}`});
const cursorFor = (offset: number) => Buffer.from(String(offset)).toString('base64url');

async function list(token: string, query: Record<string, string>) {
  const response = await backend(ENDPOINT, {method: 'GET', headers: bearer(token)}, query);
  return response.ok ? listSchema.parse(await response.json()) : null;
}

/** One page of branches, or `null` when the backend cannot be read. */
export async function readBranches(token: string, filters: Filters): Promise<BranchPage | null> {
  const {search, city, status, page} = filters;
  const query = Object.fromEntries(Object.entries({search, city, status}).filter(([, value]) => value));
  try {
    const data = await list(token, {...query, limit: String(PAGE_SIZE), ...(page > 1 ? {cursor: cursorFor((page - 1) * PAGE_SIZE)} : {})});
    return data && {rows: data.rows, total: data.total, allTotal: data.all_total, cities: data.options.city};
  } catch {
    return null;
  }
}

/** Every active branch, for the stylist dropdowns. A branch login gets only its own. */
export async function readActiveBranches(token: string): Promise<Branch[]> {
  const found: Branch[] = [];
  try {
    let cursor: string | null | undefined;
    for (let page = 0; page < 10; page += 1) {
      const data = await list(token, {status: 'active', limit: '100', ...(cursor ? {cursor} : {})});
      if (!data) break;
      found.push(...data.rows);
      cursor = data.next_cursor;
      if (!cursor) break;
    }
  } catch {
    // The dropdown then has nothing to choose, and the form says so.
  }
  return found;
}

/** One branch with the address of its logo, or `null`. */
export async function readLogoAddress(token: string, id: string): Promise<string | null> {
  const response = await backend(ENDPOINT, {method: 'GET', headers: bearer(token)}, {}, `/${id}`);
  if (!response.ok) return null;
  const parsed = z.object({rows: z.array(z.object({values: z.object({logo_url: z.string()})})).min(1)}).safeParse(await response.json());
  return parsed.success ? parsed.data.rows[0]!.values.logo_url || null : null;
}

