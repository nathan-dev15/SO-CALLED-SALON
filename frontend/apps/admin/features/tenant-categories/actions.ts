'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Business types picked on Create tenant. The API checks all of this again.

const category = z.object({
  name: z.string().trim().min(1).max(60),
  position: z.string().regex(/^\d{0,4}$/),
  active: z.enum(['true', 'false']).transform((v) => v === 'true'),
  image_upload_id: z.union([z.uuid(), z.literal('')]),
});
const failed = (message: string): ActionResult => ({ok: false, message});

async function writer() {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'tenant-categories', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return {endpoint: mod.endpoint, token};
}

async function send({endpoint, token}: Awaited<ReturnType<typeof writer>>, method: string, body: unknown, suffix: string, done: string, conflict: string): Promise<ActionResult> {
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
  if (status === 404) return failed('This category was not found. Reload the page.');
  if (status === 409) return failed(conflict);
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

/** A new category without `id`, otherwise that category's changes. */
export async function saveCategory(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const who = await writer();
  if ((id !== undefined && !z.uuid().safeParse(id).success) || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = category.safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Enter a name of up to 60 characters. Order is a whole number.');
  const {name, position, active, image_upload_id} = parsed.data;
  const values = {name, ...(position === '' ? {} : {position: Number(position)}), active, image_upload_id};
  return send(who, id === undefined ? 'POST' : 'PATCH', {id, values}, '', id === undefined ? 'Category added.' : 'Category saved.', 'A category of that name already exists.');
}

export async function deleteCategory(id: string, _previous: ActionResult): Promise<ActionResult> {
  const who = await writer();
  if (!z.uuid().safeParse(id).success) return failed('Invalid request.');
  return send(who, 'DELETE', undefined, `/${id}`, 'Category deleted.', 'Tenants use this category. Set it to Inactive instead.');
}
