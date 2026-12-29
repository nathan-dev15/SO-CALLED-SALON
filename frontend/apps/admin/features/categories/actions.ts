'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {moduleFor} from '../management/config';
import {authorize} from '../management/repository';

// Global service categories (admin API). Create, rename and retire; there is no delete — the backend answers
// 405, because services point at a category. Retiring is `PATCH {active:false}`. One dedicated feature action
// per shape, following features/salons/actions.ts, because the generic editor cannot carry an `active` toggle.

const name = z.string().trim().min(1).max(120);
const description = z.string().trim().max(500);
// A GST code id to attach, or "" for none. The backend turns "" into NULL and checks the code is eligible.
const gstCodeId = z.string().refine((value) => value === '' || z.uuid().safeParse(value).success, 'not a valid GST code id');
const categoryId = z.uuid();
const failed = (message: string): ActionResult => ({ok: false, message});

async function writerToken(): Promise<string> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'categories', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return token;
}

type Write = {method: 'POST' | 'PATCH'; body: object; saved: string};
async function write(token: string, {method, body, saved}: Write): Promise<ActionResult> {
  let status: number;
  try {
    const response = await backend(moduleFor('SUPER_ADMIN', 'categories')!.endpoint, {
      method,
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify(body),
    });
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: saved};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This category was not found. Reload the page.');
  if (status === 409) return failed('A category of that name already exists.');
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

type CategoryValues = {name: string; description?: string; gst_code_id?: string};

export async function createCategory(_previous: ActionResult, form: FormData): Promise<ActionResult> {
  const token = await writerToken();
  if (!(form instanceof FormData)) return failed('Invalid request.');
  const parsed = z.object({name, description: description.optional(), gst_code_id: gstCodeId.optional()}).safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check all fields.');
  const values: CategoryValues = {name: parsed.data.name};
  if (parsed.data.description) values.description = parsed.data.description;
  if (parsed.data.gst_code_id !== undefined) values.gst_code_id = parsed.data.gst_code_id;
  return write(token, {method: 'POST', body: {values}, saved: 'Category created.'});
}

export async function renameCategory(id: string, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const token = await writerToken();
  if (!categoryId.safeParse(id).success || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = z.object({name, description: description.optional(), gst_code_id: gstCodeId.optional()}).safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check all fields.');
  const values: CategoryValues = {name: parsed.data.name};
  if (parsed.data.description !== undefined) values.description = parsed.data.description;
  if (parsed.data.gst_code_id !== undefined) values.gst_code_id = parsed.data.gst_code_id;
  return write(token, {method: 'PATCH', body: {id, values}, saved: 'Category saved.'});
}

export async function setCategoryActive(id: string, active: boolean, _previous: ActionResult): Promise<ActionResult> {
  const token = await writerToken();
  if (!categoryId.safeParse(id).success || typeof active !== 'boolean') return failed('Invalid request.');
  return write(token, {method: 'PATCH', body: {id, values: {active}}, saved: active ? 'Category restored.' : 'Category retired.'});
}
