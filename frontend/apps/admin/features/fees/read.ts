import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

const schema = z.object({
  rows: z.array(z.object({id: z.string().min(1), values: z.object({from_amount: z.string(), fee: z.string()})})),
  launch_waiver: z.boolean(),
});
export type FeePolicy = z.infer<typeof schema>;
export type Slab = FeePolicy['rows'][number];

/** The slabs (lowest first) and the waiver. `data` is null when the backend cannot be read. */
export async function readPolicy(): Promise<{data: FeePolicy | null; canWrite: boolean}> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'fees');
  const canWrite = session.permissions.includes(mod.writePermission);
  try {
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}});
    return {data: response.ok ? schema.parse(await response.json()) : null, canWrite};
  } catch {
    return {data: null, canWrite};
  }
}
