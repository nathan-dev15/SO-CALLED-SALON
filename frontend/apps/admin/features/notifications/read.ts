import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

const schema = z.object({
  rows: z.array(z.object({
    id: z.string().min(1),
    values: z.object({
      category: z.enum(['salons', 'reviews']),
      title: z.string(),
      body: z.string(),
      // A screen of this app, never an outside address.
      href: z.string().regex(/^\/dashboard(\/[a-z-]+)?$/),
      at: z.iso.datetime({offset: true}),
      read: z.boolean(),
    }),
  })),
  total: z.number().int().nonnegative(),
  all_total: z.number().int().nonnegative(),
  unread: z.number().int().nonnegative(),
});
export type Inbox = z.infer<typeof schema>;
export type Notification = Inbox['rows'][number];
export type InboxQuery = {state: '' | 'unread' | 'read'; category: '' | 'salons' | 'reviews'; page: number; per: number};

/** One page of the inbox. `data` is null when the backend cannot be read. */
export async function readInbox(query: InboxQuery): Promise<{data: Inbox | null; canWrite: boolean}> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'notifications');
  const canWrite = session.permissions.includes(mod.writePermission);
  const params: Record<string, string> = {limit: String(query.per)};
  if (query.state) params.state = query.state;
  if (query.category) params.category = query.category;
  // The API's cursor is the row offset.
  if (query.page > 1) params.cursor = Buffer.from(String((query.page - 1) * query.per)).toString('base64url');
  try {
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, params);
    return {data: response.ok ? schema.parse(await response.json()) : null, canWrite};
  } catch {
    return {data: null, canWrite};
  }
}
