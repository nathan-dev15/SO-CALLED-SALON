import 'server-only';
import {cookies} from 'next/headers';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {cookieName, validateToken} from '../../lib/session';
import type {Result} from './model';
import {refusal} from './errors';

// Uploads are open to customers and salon partners alike; the backend owns each row by account.
const UPLOADER_ROLES = new Set(['CUSTOMER', 'TENANT_ADMIN', 'STYLIST']);

type Options = {body?: unknown; method?: string; suffix?: string};

/** One signed-in-uploader call to the backend. `suffix` addresses a record, e.g. `/<id>/complete`. */
export async function request<T>(
  endpoint: string,
  schema: z.ZodType<T>,
  {body, method = 'POST', suffix = ''}: Options = {},
): Promise<Result<T>> {
  try {
    const token = (await cookies()).get(cookieName)?.value;
    const role = token ? (await validateToken(token))?.role : undefined;
    if (!token || !role || !UPLOADER_ROLES.has(role)) {
      return {ok: false, error: 'Please sign in to manage files.'};
    }
    const headers: Record<string, string> = {Authorization: `Bearer ${token}`};
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const response = await backend(
      endpoint,
      {method, headers, ...(body === undefined ? {} : {body: JSON.stringify(body)})},
      {},
      suffix,
    );
    if (!response.ok) return {ok: false, ...(await refusal(response))};
    return {ok: true, data: schema.parse(await response.json())};
  } catch {
    return {ok: false, error: 'Service unavailable or invalid API response.'};
  }
}
