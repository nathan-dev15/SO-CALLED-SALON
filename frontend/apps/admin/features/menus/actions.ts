'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Menu entries are a record only: no portal reads them yet. The API checks all of this again.

const entry = z.object({
  portal: z.enum(['customer', 'salon', 'stylist', 'admin']),
  label: z.string().trim().min(1).max(60),
  route: z.string().trim().max(120).regex(/^\/([a-z0-9-]+(\/[a-z0-9-]+)*)?$/),
  position: z.string().regex(/^\d{1,3}$/).transform(Number),
  active: z.enum(['true', 'false']).transform((v) => v === 'true'),
});
const failed = (message: string): ActionResult => ({ok: false, message});

async function writer() {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'menus', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return {endpoint: mod.endpoint, token};
}

async function send({endpoint, token}: Awaited<ReturnType<typeof writer>>, method: string, body: unknown, suffix: string, done: string): Promise<ActionResult> {
  let status: number;
  try {
    const response = await backend(endpoint, {
      method,
      headers: {Authorization: `Bearer ${token}`, ...(body === undefined ? {} : {'Content-Type': 'application/json'})},
      ...(body === undefined ? {} : {body: JSON.stringify(body)}),
    }, {}, suffix);
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: done};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This entry was not found. Reload the page.');
  if (status === 409) return failed('This portal already has an entry for that route.');
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

/** A new entry without `id`, otherwise that entry's changes. */
export async function saveEntry(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const who = await writer();
  if ((id !== undefined && !z.uuid().safeParse(id).success) || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = entry.safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check all fields. A route starts with / and uses small letters, numbers and hyphens.');
  return send(who, id === undefined ? 'POST' : 'PATCH', {id, values: parsed.data}, '', id === undefined ? 'Entry added.' : 'Entry saved.');
}

export async function deleteEntry(id: string, _previous: ActionResult): Promise<ActionResult> {
  const who = await writer();
  if (!z.uuid().safeParse(id).success) return failed('Invalid request.');
  return send(who, 'DELETE', undefined, `/${id}`, 'Entry deleted.');
}
