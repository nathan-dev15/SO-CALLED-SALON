import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';

const details = z.object({email: z.string(), name: z.string(), phone: z.string(), picture_upload_id: z.string().nullable()});

/** The signed-in admin's own account, or null when it cannot be read. */
export async function readAccount(token: string) {
  try {
    const response = await backend('SUPER_ADMIN_ACCOUNT_PATH', {method: 'GET', headers: {Authorization: `Bearer ${token}`}});
    return response.ok ? details.parse(await response.json()) : null;
  } catch {
    return null;
  }
}
