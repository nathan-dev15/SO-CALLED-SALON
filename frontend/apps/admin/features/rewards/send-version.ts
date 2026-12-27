import 'server-only';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// The one request every versioned policy action makes: reward policies and membership plans.

type Request = {
  /** Undefined for a new draft. */
  id: string | undefined;
  method: 'POST' | 'PATCH' | 'DELETE';
  /** Left out: the body is refused. `null`: the request has none. */
  values?: Record<string, string | number> | null | undefined;
  activate?: boolean;
  done: string;
  invalid?: string;
};

const failed = (message: string): ActionResult => ({ok: false, message});

export async function sendVersion(slug: 'rewards' | 'memberships', {id, method, values, activate, done, invalid}: Request): Promise<ActionResult> {
  const {mod, token} = await authorize('SUPER_ADMIN', slug, true);
  if (id !== undefined && !z.uuid().safeParse(id).success) return failed('Invalid request.');
  if (values === undefined) return failed(invalid ?? 'Invalid request.');
  // PATCH names the record in its body; the other two writes to one record name it in the path.
  const suffix = id === undefined || method === 'PATCH' ? '' : `/${id}${activate ? '/activate' : ''}`;
  let status: number;
  try {
    const response = await backend(mod.endpoint, {
      method,
      headers: {Authorization: `Bearer ${token}`, ...(values ? {'Content-Type': 'application/json'} : {})},
      ...(values ? {body: JSON.stringify(method === 'PATCH' ? {id, values} : {values})} : {}),
    }, {}, suffix);
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: done};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This draft was not found. Reload the page.');
  if (status === 409) return failed('This is no longer a draft. Reload the page.');
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}
