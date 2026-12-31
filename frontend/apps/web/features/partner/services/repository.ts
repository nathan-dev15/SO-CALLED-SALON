import 'server-only';
import type {ListQuery, ListResult} from '@salon/ui/list/query';
import {backend} from '../../../lib/backend';
import {choicesResponse, listResponse, refusalResponse, SERVICES, type Choices} from './model';

/** Typed client for the services. Callers check the session and the permission before they call it. */
const PATH = 'TENANT_ADMIN_SERVICES_PATH';
const bearer = (token: string) => ({Authorization: `Bearer ${token}`});

function params(query: ListQuery, page: number) {
  const result: Record<string, string> = {limit: String(query.per), sort: query.sort};
  // The API's cursor is the row offset.
  if (page > 1) result.cursor = Buffer.from(String((page - 1) * query.per)).toString('base64url');
  if (query.search) result.search = query.search;
  if (query.desc) result.desc = 'true';
  for (const {key} of SERVICES.filters) {
    const value = query.filters[key]?.[0];
    if (value) result[key] = value;
  }
  return result;
}

/** One page of the list, or `null` when it could not be loaded. */
export async function readServices(token: string, query: ListQuery): Promise<ListResult | null> {
  const read = async (page: number) => {
    const response = await backend(PATH, {headers: bearer(token)}, params(query, page));
    return response.ok ? listResponse.parse(await response.json()) : null;
  };
  try {
    let page = query.page;
    let data = await read(page);
    // A page past the end (an old address) shows the last page instead of nothing.
    if (data && data.total > 0 && data.rows.length === 0 && page > 1) {
      page = Math.ceil(data.total / query.per);
      data = await read(page);
    }
    return data && {rows: data.rows, total: data.total, all: data.all_total, page, options: data.options};
  } catch {
    return null;
  }
}

/** The categories and stylists the form offers, or `null` when they could not be loaded. */
export async function readChoices(token: string): Promise<Choices | null> {
  try {
    const response = await backend(PATH, {headers: bearer(token)}, {}, '/choices');
    return response.ok ? choicesResponse.parse(await response.json()) : null;
  } catch {
    return null;
  }
}

/** Forwards an uploaded file to the import endpoint as multipart. `null` means no answer.
 * The `Content-Type` is left unset so `fetch` adds the multipart boundary itself. */
export async function sendImport(token: string, step: 'preview' | 'commit', file: Blob): Promise<Response | null> {
  const form = new FormData();
  form.append('file', file, 'services.xlsx');
  const suffix = step === 'preview' ? '/import/preview' : '/import';
  try {
    return await backend(PATH, {method: 'POST', headers: bearer(token), body: form}, {}, suffix);
  } catch {
    return null;
  }
}

/** `null` when it is saved; otherwise the status and the code of the refusal. Status 0: no answer. */
export async function writeService(token: string, method: 'POST' | 'PATCH', body: object): Promise<{status: number; code?: string} | null> {
  try {
    const response = await backend(PATH, {method, headers: {...bearer(token), 'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    if (response.ok) return null;
    const refusal = refusalResponse.safeParse(await response.json().catch(() => null));
    return {status: response.status, code: refusal.data?.error.code};
  } catch {
    return {status: 0};
  }
}
