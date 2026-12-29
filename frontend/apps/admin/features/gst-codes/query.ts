import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Configuration only: these codes are not applied to any booking, invoice or subscription.
const schema = z.object({
  rows: z.array(
    z.object({
      id: z.string().min(1),
      values: z.object({
        code: z.string(),
        name: z.string(),
        description: z.string(),
        rate: z.string(),
        itc_allowed: z.boolean(),
        used_for: z.enum(['salon_service', 'platform_fee']),
        active: z.boolean(),
      }),
    }),
  ),
});
export type GstList = z.infer<typeof schema>;
export type GstCode = GstList['rows'][number];

/** Every GST code, active and retired. `data` is null when the backend cannot be read. */
export async function readGstCodes(): Promise<{data: GstCode[] | null; canWrite: boolean}> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'gst-codes');
  const canWrite = session.permissions.includes(mod.writePermission);
  try {
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}});
    return {data: response.ok ? schema.parse(await response.json()).rows : null, canWrite};
  } catch {
    return {data: null, canWrite};
  }
}
