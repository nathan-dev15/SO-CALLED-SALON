'use server';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui/confirm';
import {authorize} from '../../management/repository';
import {backend} from '../../../lib/backend';
import {CHECK_FIELDS, checkBranch, type Entry, type FieldErrors, type SaveResult} from './model';

const entrySchema = z.object({
  name: z.string().max(500), login_id: z.string().max(100), password: z.string().max(256), confirm: z.string().max(256),
  address: z.string().max(600), city: z.string().max(600), state: z.string().max(600), postal_code: z.string().max(20),
  phone: z.string().max(100), status: z.string().max(20),
  logo_upload_id: z.union([z.literal(''), z.guid()]).optional(),
  saved_login_id: z.string().max(100).optional(),
});

const refused = (message: string, errors?: FieldErrors): SaveResult => ({ok: false, message, ...(errors ? {errors} : {})});

// The message is chosen here by code and status; the backend's own text is not shown.
function wordRefusal(status: number, code: string): SaveResult {
  if (code === 'branch_name_taken') return refused(CHECK_FIELDS, {name: 'A branch with this name already exists.'});
  if (code === 'login_id_taken') return refused(CHECK_FIELDS, {login_id: 'This User ID is already taken.'});
  if (code === 'image_too_large') return refused(CHECK_FIELDS, {logo: 'The logo must be 2 MB or smaller.'});
  if (code === 'image_not_available') return refused(CHECK_FIELDS, {logo: 'That logo could not be used. Choose it again.'});
  if (code === 'main_branch') return refused(CHECK_FIELDS, {status: 'Your main branch cannot be made inactive.'});
  if (status === 401) return refused('Your session has ended. Sign in again.');
  if (status === 403) return refused('You do not have permission to save this.');
  if (status === 404) return refused('This branch no longer exists. Reload the page.');
  if (status === 422) return refused('The server did not accept these details. Check them and try again.');
  if (status === 429) return refused('Too many requests. Wait a moment and try again.');
  return refused('The service is unavailable. Try again in a moment.');
}

async function errorCode(response: Response) {
  const body = z.object({error: z.object({code: z.string()})}).safeParse(await response.json().catch(() => null));
  return body.success ? body.data.error.code : '';
}

/** Adds a branch (`id` undefined) or saves one. The arguments are whatever the caller sent. */
export async function saveBranch(id: unknown, input: unknown): Promise<SaveResult> {
  const {token, mod} = await authorize('TENANT_ADMIN', 'branches', true);
  const branchId = id === undefined ? undefined : z.guid().safeParse(id);
  const parsed = entrySchema.safeParse(input);
  if (!parsed.success || (branchId && !branchId.success)) return refused('Invalid request.');
  const {logo_upload_id, saved_login_id, ...entry} = parsed.data;
  const errors = checkBranch(entry satisfies Entry, branchId ? {login_id: saved_login_id ?? ''} : undefined);
  if (Object.keys(errors).length) return refused(CHECK_FIELDS, errors);

  const trimmed = (name: keyof Entry) => entry[name].trim();
  const values: Record<string, string> = Object.fromEntries(
    (['name', 'address', 'city', 'state', 'postal_code', 'phone', 'status'] as const).map((name) => [name, trimmed(name)]),
  );
  if (trimmed('login_id')) values.login_id = trimmed('login_id').toLowerCase();
  if (entry.password) values.password = entry.password; // never trimmed
  if (logo_upload_id !== undefined) values.logo_upload_id = logo_upload_id;
  try {
    const response = await backend(mod.endpoint, {
      method: branchId ? 'PATCH' : 'POST',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify(branchId ? {id: branchId.data, values} : {values}),
    });
    if (!response.ok) return wordRefusal(response.status, await errorCode(response));
  } catch {
    return refused('The service is unavailable. Try again in a moment.');
  }
  revalidatePath('/partner', 'layout');
  return {ok: true, message: branchId ? 'Branch saved.' : 'Branch added.'};
}

const DELETE_REFUSALS: Record<string, string> = {
  main_branch: 'Your main branch cannot be deleted. It supplies your public listing.',
  branch_has_stylists: 'This branch still has stylists. Move them to another branch first.',
  branch_has_bookings: 'This branch still has upcoming bookings.',
};

export async function deleteBranch(id: unknown): Promise<ActionResult> {
  const {token, mod} = await authorize('TENANT_ADMIN', 'branches', true);
  const branchId = z.guid().safeParse(id);
  if (!branchId.success) return {ok: false, message: 'Invalid request.'};
  try {
    const response = await backend(mod.endpoint, {method: 'DELETE', headers: {Authorization: `Bearer ${token}`}}, {}, `/${branchId.data}`);
    if (response.status === 409) return {ok: false, message: DELETE_REFUSALS[await errorCode(response)] ?? 'This branch cannot be deleted.'};
    if (!response.ok) return {ok: false, message: wordRefusal(response.status, '').message};
  } catch {
    return {ok: false, message: 'The service is unavailable. Try again in a moment.'};
  }
  revalidatePath('/partner', 'layout');
  return {ok: true, message: 'Branch deleted.'};
}

export type BranchStylist = {id: string; name: string; email: string; status: string};
const stylistList = z.object({
  rows: z.array(z.object({id: z.string(), values: z.object({name: z.string(), email: z.string(), status: z.string()})})).default([]),
});

/** The stylists of one branch, for its View panel. `null` when they cannot be read. */
export async function branchStylists(id: unknown): Promise<BranchStylist[] | null> {
  const {token, mod} = await authorize('TENANT_ADMIN', 'stylists');
  const branchId = z.guid().safeParse(id);
  if (!branchId.success) return null;
  try {
    const response = await backend(mod.endpoint, {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, {branch_id: branchId.data, limit: '100'});
    if (!response.ok) return null;
    return stylistList.parse(await response.json()).rows.map(({id: stylist, values}) => ({id: stylist, ...values}));
  } catch {
    return null;
  }
}
