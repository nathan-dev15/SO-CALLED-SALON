import 'server-only';
import type {z} from 'zod';
import {backend} from '../../../lib/backend';
import {categoriesResponse, refusalResponse, salonResponse, type Category, type Changes, type Listing, type ShopProfile} from './model';

/** Typed client for the shop profile. Callers check the session and the permission before they call it. */
const bearer = (token: string) => ({Authorization: `Bearer ${token}`});

async function read<T>(endpoint: string, token: string, schema: z.ZodType<T>): Promise<T | null> {
  try {
    const response = await backend(endpoint, {headers: bearer(token)});
    return response.ok ? schema.parse(await response.json()) : null;
  } catch {
    return null;
  }
}

/** `null` when it could not be loaded; `undefined` when the account has no salon. */
export async function readShopProfile(token: string): Promise<ShopProfile | null | undefined> {
  const data = await read('TENANT_ADMIN_SALON_PATH', token, salonResponse);
  if (!data) return null;
  const row = data.rows[0];
  return row && {...row.values, id: row.id};
}

/** The categories an owner may choose, or `null` when the list is not available. */
export async function readCategories(token: string): Promise<Category[] | null> {
  const data = await read('TENANT_ADMIN_SALON_CATEGORIES_PATH', token, categoriesResponse);
  return data && data.rows.map((row) => ({id: row.id, name: row.values.name}));
}

/** Asks the public marketplace, as a customer would: no session is sent. */
export async function readListing(listingId: string): Promise<Listing> {
  if (!listingId) return 'not_listed';
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(listingId)) return 'unknown';
  try {
    const response = await backend('API_MARKETPLACE_PATH', {}, {}, `/${listingId}`);
    return response.ok ? 'listed' : response.status === 404 ? 'not_listed' : 'unknown';
  } catch {
    return 'unknown';
  }
}

/** `null` when it is saved; otherwise the status and the code of the refusal. Status 0: no answer. */
export async function patchShopProfile(token: string, id: string, values: Changes): Promise<{status: number; code?: string} | null> {
  try {
    const response = await backend('TENANT_ADMIN_SALON_PATH', {
      method: 'PATCH',
      headers: {...bearer(token), 'Content-Type': 'application/json'},
      body: JSON.stringify({id, values}),
    });
    if (response.ok) return null;
    const refusal = refusalResponse.safeParse(await response.json().catch(() => null));
    return {status: response.status, code: refusal.data?.error.code};
  } catch {
    return {status: 0};
  }
}
