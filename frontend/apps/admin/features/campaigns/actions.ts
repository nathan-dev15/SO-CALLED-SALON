'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';
import type {Kind} from './query';

// Add, edit and delete campaign drafts. Drafts only: nothing is sent, granted, placed or sold.

const name = z.string().trim().min(1).max(120);
const note = z.string().trim().min(1).max(500);
const whole = (min: number, max: number) => z.string().trim().regex(/^\d{1,7}$/).transform(Number).pipe(z.number().int().min(min).max(max));
const schemas = {
  referral: z
    .object({referrer_points: whole(0, 1_000_000), friend_points: whole(0, 1_000_000), invite_limit: whole(1, 10_000)})
    .transform((config) => ({config})),
  sponsored: z
    .object({name, placement_note: note, starts_on: z.iso.date(), ends_on: z.iso.date()})
    .refine((v) => v.ends_on >= v.starts_on)
    .transform(({name: title, ...config}) => ({name: title, config})),
  package: z
    .object({name, services: note, visits: whole(2, 1000), price: z.string().trim().regex(/^\d{1,8}(\.\d{1,2})?$/).refine((v) => Number(v) > 0)})
    .transform(({name: title, ...config}) => ({name: title, config})),
};
const failed = (message: string): ActionResult => ({ok: false, message});

async function writer() {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'campaigns', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return {endpoint: mod.endpoint, token};
}

async function send(request: () => Promise<Response>, done: string): Promise<ActionResult> {
  let status: number;
  try {
    const response = await request();
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: done};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This draft was not found. Reload the page.');
  if (status === 409) return failed('A referral draft already exists. Reload the page.');
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

/** `id` is undefined for a new draft. */
export async function saveDraft(kind: Kind, id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const {endpoint, token} = await writer();
  if (!Object.hasOwn(schemas, kind) || (id !== undefined && !z.uuid().safeParse(id).success) || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = schemas[kind].safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check all fields.');
  const values = {kind, ...parsed.data};
  return send(
    () => backend(endpoint, {
      method: id === undefined ? 'POST' : 'PATCH',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify(id === undefined ? {values} : {id, values}),
    }),
    'Draft saved.',
  );
}

export async function deleteDraft(id: string, _previous: ActionResult): Promise<ActionResult> {
  const {endpoint, token} = await writer();
  if (!z.uuid().safeParse(id).success) return failed('Invalid request.');
  return send(() => backend(endpoint, {method: 'DELETE', headers: {Authorization: `Bearer ${token}`}}, {}, `/${id}`), 'Draft deleted.');
}
