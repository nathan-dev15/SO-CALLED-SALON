'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Hide and restore. Super Admin changes a review's status and nothing else.

const failed = (message: string): ActionResult => ({ok: false, message});

export async function setReviewStatus(id: string, status: 'visible' | 'hidden', _previous: ActionResult): Promise<ActionResult> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'reviews', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  if (!z.uuid().safeParse(id).success || !z.enum(['visible', 'hidden']).safeParse(status).success) return failed('Invalid request.');
  let code: number;
  try {
    const response = await backend(mod.endpoint, {
      method: 'PATCH',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({id, values: {status}}),
    });
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: status === 'hidden' ? 'Review hidden.' : 'Review restored.'};
    }
    code = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (code === 404) return failed('This review was not found. Reload the page.');
  if (code === 422) return failed('The backend refused this change.');
  if (code === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}
