'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Read marks only. Nothing is sent to anyone.

const key = z.string().regex(/^(salon_pending|salon_approved|review):[0-9a-f-]{36}$/);

/** One notification by its key, or every one without it. */
export async function markRead(id: string | undefined, _previous: ActionResult): Promise<ActionResult> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'notifications', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  if (id !== undefined && !key.safeParse(id).success) return {ok: false, message: 'Invalid request.'};
  try {
    const response = await backend(mod.endpoint, {
      method: 'POST',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({values: id === undefined ? {all: true} : {key: id}}),
    }, {}, '/read');
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: ''};
    }
    if (response.status === 404) return {ok: false, message: 'This notification is gone. Reload the page.'};
  } catch {
    // Reported below.
  }
  return {ok: false, message: 'Service unavailable. Try again.'};
}
