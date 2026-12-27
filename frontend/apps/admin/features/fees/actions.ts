'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// The fee policy is configuration: nothing here charges anyone.

const amount = z.string().trim().regex(/^\d{1,8}(\.\d{1,2})?$/);
const newSlab = z.object({from_amount: amount, fee: amount});
// The slab that starts at 0 cannot be moved, so its form sends the fee alone.
const changedSlab = z.object({from_amount: amount.optional(), fee: amount});

const failed = (message: string): ActionResult => ({ok: false, message});
const validId = (id: unknown) => z.uuid().safeParse(id).success;

async function writer() {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'fees', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return {endpoint: mod.endpoint, token};
}

type Writer = Awaited<ReturnType<typeof writer>>;

async function send({endpoint, token}: Writer, method: string, body: unknown, suffix: string, done: string, conflict: string): Promise<ActionResult> {
  let status: number;
  try {
    const response = await backend(endpoint, {
      method,
      headers: {Authorization: `Bearer ${token}`, ...(body === undefined ? {} : {'Content-Type': 'application/json'})},
      ...(body === undefined ? {} : {body: JSON.stringify(body)}),
    }, {}, suffix);
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: done};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This slab was not found. Reload the page.');
  if (status === 409) return failed(conflict);
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

/** `id` is undefined for a new slab. */
export async function saveSlab(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const who = await writer();
  if ((id !== undefined && !validId(id)) || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = (id === undefined ? newSlab : changedSlab).safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check both fields. Amounts are numbers such as 200 or 0.');
  return send(
    who,
    id === undefined ? 'POST' : 'PATCH',
    {id, values: parsed.data},
    '',
    id === undefined ? 'Slab added.' : 'Slab saved.',
    'A slab already starts at that amount.',
  );
}

export async function deleteSlab(id: string, _previous: ActionResult): Promise<ActionResult> {
  const who = await writer();
  if (!validId(id)) return failed('Invalid request.');
  return send(who, 'DELETE', undefined, `/${id}`, 'Slab deleted.', 'The slab that starts at 0 cannot be deleted.');
}

export async function setWaiver(on: boolean, _previous: ActionResult): Promise<ActionResult> {
  const who = await writer();
  if (typeof on !== 'boolean') return failed('Invalid request.');
  return send(who, 'PATCH', {values: {launch_waiver: on}}, '/waiver', `Launch waiver turned ${on ? 'on' : 'off'}.`, 'The waiver could not be changed. Reload the page.');
}
