import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {moduleFor} from '../management/config';
import {authorize} from '../management/repository';

const schema = z.object({rows: z.array(z.object({id: z.string(), values: z.object({name: z.string()})}))});

/** The categories a tenant can be filed under, in the Super Admin's order. Null when they cannot be read. */
export async function activeCategories(): Promise<{id: string; label: string}[] | null> {
  const {token, session} = await authorize('SUPER_ADMIN', 'tenants');
  const mod = moduleFor('SUPER_ADMIN', 'tenant-categories')!;
  // Without the permission the dropdown is empty rather than the whole screen missing.
  if (!session.permissions.includes(mod.permission)) return null;
  try {
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, {status: 'active', limit: '100'});
    if (!response.ok) return null;
    return schema.parse(await response.json()).rows.map((row) => ({id: row.id, label: row.values.name}));
  } catch {
    return null;
  }
}
