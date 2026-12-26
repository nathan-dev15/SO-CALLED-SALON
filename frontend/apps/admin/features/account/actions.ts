'use server';
import {cookies} from 'next/headers';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {cookieName, getSession} from '../../lib/session';

export type AccountResult = {ok: boolean; message: string};

const profile = z.object({name: z.string().trim().min(1).max(120), phone: z.string().trim().max(20).regex(/^[0-9+ ()-]*$/)});
const password = z.object({current_password: z.string().min(1).max(256), new_password: z.string().min(12).max(128), otp: z.string().regex(/^\d{6}$/)});
const uploadId = z.string().regex(/^[A-Za-z0-9_-]{1,128}$/).nullable();

async function send(method: string, suffix: string, body: unknown, done: string, refused: string): Promise<AccountResult> {
  try {
    const token = (await cookies()).get(cookieName)?.value;
    const session = token ? await getSession() : null;
    if (!token || !session || session.role !== 'SUPER_ADMIN' || !session.mfa_verified) return {ok: false, message: 'Please sign in again.'};
    const response = await backend('SUPER_ADMIN_ACCOUNT_PATH', {method, headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'}, body: JSON.stringify(body)}, {}, suffix);
    if (response.status === 429) return {ok: false, message: 'Too many attempts. Wait a while and try again.'};
    if (!response.ok) return {ok: false, message: refused};
    revalidatePath('/dashboard/account');
    return {ok: true, message: done};
  } catch {
    return {ok: false, message: 'Service unavailable. Nothing was changed.'};
  }
}

export async function saveProfile(_previous: AccountResult, form: FormData): Promise<AccountResult> {
  const input = profile.safeParse({name: form.get('name'), phone: form.get('phone') ?? ''});
  if (!input.success) return {ok: false, message: 'Enter a name, and a phone number using digits only.'};
  return send('PATCH', '', input.data, 'Profile saved.', 'The profile could not be saved.');
}

export async function changePassword(_previous: AccountResult, form: FormData): Promise<AccountResult> {
  if (form.get('new_password') !== form.get('confirm_password')) return {ok: false, message: 'The two new passwords do not match.'};
  const input = password.safeParse({current_password: form.get('current_password'), new_password: form.get('new_password'), otp: form.get('otp')});
  if (!input.success) return {ok: false, message: 'Use a new password of at least 12 characters and a 6-digit code.'};
  return send('POST', '/password', input.data, 'Password changed. Your other devices are signed out.', 'The current password or the code is not correct.');
}

export async function setPicture(id: string | null): Promise<AccountResult> {
  const input = uploadId.safeParse(id);
  if (!input.success) return {ok: false, message: 'Choose a valid image.'};
  return send('PUT', '/picture', {upload_id: input.data}, input.data ? 'Picture saved.' : 'Picture removed.', 'The picture could not be saved.');
}
