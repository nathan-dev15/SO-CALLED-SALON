import 'server-only';
import {cookies} from 'next/headers';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {cookieName, getSession} from '../../lib/session';
import type {Result} from './model';

// Managing the home-page promo banner is a platform-settings write, so every upload call checks the Super Admin
// session, MFA and the `super_admin.settings.write` permission before the backend is touched.
type Options = {body?: unknown; method?: string; suffix?: string};

export async function request<T>(
  endpoint: string,
  schema: z.ZodType<T>,
  {body, method = 'POST', suffix = ''}: Options = {},
): Promise<Result<T>> {
  try {
    const token = (await cookies()).get(cookieName)?.value;
    const session = token ? await getSession() : null;
    if (!token || !session || session.role !== 'SUPER_ADMIN' || !session.mfa_verified || !session.permissions.includes('super_admin.settings.write')) {
      return {ok: false, error: 'You are not allowed to do that.'};
    }
    const headers: Record<string, string> = {Authorization: `Bearer ${token}`};
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const response = await backend(
      endpoint,
      {method, headers, ...(body === undefined ? {} : {body: JSON.stringify(body)})},
      {},
      suffix,
    );
    if (!response.ok) return {ok: false, error: response.status === 429 ? 'Too many requests. Wait a moment and try again.' : 'The upload was refused. Try again.'};
    return {ok: true, data: schema.parse(await response.json())};
  } catch {
    return {ok: false, error: 'Service unavailable or invalid response.'};
  }
}
