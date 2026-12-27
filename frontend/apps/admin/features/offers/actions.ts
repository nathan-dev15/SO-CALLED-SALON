'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Platform-funded offers (admin API): create, edit and delete a draft. The API checks all of this again.

const offerId = z.uuid();
const offer = z.object({
  name: z.string().trim().min(1).max(120),
  eligibility: z.string().trim().max(255),
  discount_type: z.enum(['percent', 'amount', 'fixed_price']),
  value: z.string().trim().regex(/^\d{1,8}(\.\d{1,2})?$/),
  starts_on: z.iso.date(),
  ends_on: z.iso.date(),
  status: z.enum(['draft', 'active', 'paused']),
});
const failed = (message: string): ActionResult => ({ok: false, message});

async function writerToken(): Promise<string> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'offers', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return token;
}

type Write = {method: 'POST' | 'PATCH' | 'DELETE'; body?: object; suffix?: string; saved: string};
async function write(token: string, {method, body, suffix, saved}: Write): Promise<ActionResult> {
  let status: number;
  try {
    const response = await backend('SUPER_ADMIN_OFFERS_PATH', {
      method,
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      ...(body ? {body: JSON.stringify(body)} : {}),
    }, {}, suffix);
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: saved};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This offer was not found. Reload the page.');
  if (status === 409) return failed('Only a draft offer can be deleted. Reload the page.');
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

/** A new offer without `id`, otherwise that offer's changes. */
export async function saveOffer(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const token = await writerToken();
  if ((id !== undefined && !offerId.safeParse(id).success) || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = offer.safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check all fields.');
  const values = parsed.data;
  const amount = Number(values.value);
  if (values.discount_type !== 'fixed_price' && amount <= 0) return failed('The discount must be more than zero.');
  if (values.discount_type === 'percent' && amount > 100) return failed('A percentage is at most 100.');
  if (values.ends_on < values.starts_on) return failed('The end date must not be before the start date.');
  return id === undefined
    ? write(token, {method: 'POST', body: {values}, saved: 'Offer created.'})
    : write(token, {method: 'PATCH', body: {id, values}, saved: 'Offer saved.'});
}

export async function deleteOffer(id: string, _previous: ActionResult): Promise<ActionResult> {
  const token = await writerToken();
  if (!offerId.safeParse(id).success) return failed('Invalid request.');
  return write(token, {method: 'DELETE', suffix: `/${id}`, saved: 'Offer deleted.'});
}
