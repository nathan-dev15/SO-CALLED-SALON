'use server';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import {authorize} from '../../management/repository';
import {backend} from '../../../lib/backend';

export type StylistErrors = Partial<Record<'name' | 'email' | 'branch', string>>;
export type StylistResult = {ok: boolean; message: string; errors?: StylistErrors};

const entrySchema = z.object({name: z.string().max(500), email: z.string().max(500), branch: z.string().max(500)});

/** Adds (`id` undefined) or saves a stylist. The arguments are whatever the caller sent. */
export async function saveStylist(id: unknown, input: unknown): Promise<StylistResult> {
  const {token, mod} = await authorize('TENANT_ADMIN', 'stylists', true);
  const stylist = id === undefined ? undefined : z.guid().safeParse(id);
  const parsed = entrySchema.safeParse(input);
  if (!parsed.success || (stylist && !stylist.success)) return {ok: false, message: 'Invalid request.'};
  const name = parsed.data.name.trim();
  const email = parsed.data.email.trim();
  const branch = parsed.data.branch.trim();
  const errors: StylistErrors = {};
  if (!name) errors.name = 'Enter the name.';
  else if ([...name].length > 120) errors.name = 'The name can have at most 120 characters.';
  if (email.length > 254 || !z.email().safeParse(email).success) errors.email = 'Enter a valid email address.';
  if (!branch) errors.branch = 'Choose a branch.';
  if (Object.keys(errors).length) return {ok: false, message: 'Check the marked fields.', errors};
  let status: number;
  try {
    const response = await backend(mod.endpoint, {
      method: stylist ? 'PATCH' : 'POST',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({...(stylist ? {id: stylist.data} : {}), values: {name, email, branch}}),
    });
    status = response.status;
    if (response.ok) {
      revalidatePath('/partner', 'layout');
      return {ok: true, message: stylist ? 'Stylist saved.' : 'Stylist added.'};
    }
  } catch {
    return {ok: false, message: 'The service is unavailable. Try again in a moment.'};
  }
  const message = status === 409 ? 'This email is already in use, so the stylist was not saved.'
    : status === 422 ? 'The server did not accept these values. To correct a stylist’s email, deactivate them and invite them at the new address.'
      : status === 401 ? 'Your session has ended. Sign in again.'
        : status === 403 ? 'You do not have permission to save this.'
          : status === 404 ? 'This stylist no longer exists. Reload the page.'
            : status === 429 ? 'Too many requests. Wait a moment and try again.'
              : 'The service is unavailable. Try again in a moment.';
  return {ok: false, message};
}
