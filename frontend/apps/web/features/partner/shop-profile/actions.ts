'use server';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import {getSession} from '../../../lib/session';
import {authorize} from '../../management/repository';
import {CHECK_FIELDS, checkChanges, type SaveResult} from './model';
import {patchShopProfile} from './repository';

const refused = (message: string, errors?: SaveResult['errors']): SaveResult => ({ok: false, message, ...(errors ? {errors} : {})});

// The message is chosen here by code and status; the backend's own text is not shown.
function wordRefusal({status, code}: {status: number; code?: string}): SaveResult {
  if (code === 'category_not_available') return refused(CHECK_FIELDS, {category_id: 'This category is no longer available. Choose another one.'});
  if (code === 'image_not_available') return refused('The logo or banner could not be used. Choose the image again.');
  if (status === 422) return refused('The server did not accept these details. Check them and try again.');
  if (status === 401) return refused('Your session has ended. Sign in again.');
  if (status === 403) return refused('You do not have permission to save this.');
  if (status === 404) return refused('This shop could not be found. Reload the page.');
  if (status === 429) return refused('Too many requests. Wait a moment and try again.');
  return refused('The service is unavailable. Try again in a moment.');
}

/** Saves the changed fields of the owner's shop profile. The arguments are whatever the caller sent. */
export async function saveShopProfile(id: unknown, changes: unknown): Promise<SaveResult> {
  // `authorize` answers "not found" to an expired sign-in too, which would replace the form and lose what was typed.
  if (!(await getSession())) return {ok: false, signIn: true, message: 'We could not confirm your sign-in. What you typed is still here.'};
  const {token} = await authorize('TENANT_ADMIN', 'salon', true);
  const salonId = z.guid().safeParse(id);
  const checked = checkChanges(changes);
  if (!checked.ok && Object.keys(checked.errors).length) return refused(CHECK_FIELDS, checked.errors);
  if (!salonId.success || !checked.ok || !Object.keys(checked.changes).length) return refused('Invalid request.');
  const refusal = await patchShopProfile(token, salonId.data, checked.changes);
  if (refusal) return wordRefusal(refusal);
  revalidatePath('/partner/salon');
  return {ok: true, message: 'Your shop profile is saved.'};
}
