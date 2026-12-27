'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Moderation of a salon's own offer: block and unblock are the only writes Super Admin has.

const offerId = z.uuid();
const moderationValue = z.enum(['blocked', 'approved']);
const failed = (message: string): ActionResult => ({ok: false, message});

export async function setModeration(id: string, moderation: 'blocked' | 'approved', _previous: ActionResult): Promise<ActionResult> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'salon-offers', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  if (!offerId.safeParse(id).success || !moderationValue.safeParse(moderation).success) return failed('Invalid request.');
  let status: number;
  try {
    const response = await backend('SUPER_ADMIN_SALON_OFFERS_PATH', {
      method: 'PATCH',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({id, values: {moderation}}),
    });
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: moderation === 'blocked' ? 'Offer blocked.' : 'Offer unblocked.'};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This offer was not found. Reload the page.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}
