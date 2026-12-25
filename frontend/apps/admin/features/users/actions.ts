'use server';
import {z} from 'zod';
import type {RecordRow} from '@salon/ui';
import {readModule} from '../management/repository';

// The Super Admin user drawer reads one account's sessions and files per account, through the backend's
// `?user_id=<uuid>` filter on GET /admin/sessions and GET /admin/files — not by slicing the platform-wide 50-row
// page and matching on email. `readModule` checks the session's `super_admin.users.read` permission itself.
const uuid = z.uuid();
export type DetailResult = {ok: true; rows: RecordRow[]} | {ok: false};

async function detail(slug: 'sessions' | 'files', userId: unknown): Promise<DetailResult> {
  const parsed = uuid.safeParse(userId);
  if (!parsed.success) return {ok: false};
  const data = await readModule('SUPER_ADMIN', slug, {user_id: parsed.data, limit: '100'});
  return data ? {ok: true, rows: data.rows} : {ok: false};
}

export async function userSessions(userId: unknown): Promise<DetailResult> {
  return detail('sessions', userId);
}

export async function userFiles(userId: unknown): Promise<DetailResult> {
  return detail('files', userId);
}
