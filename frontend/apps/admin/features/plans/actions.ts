'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// Add, edit and retire a plan. There is no delete: salons point at their plan, so retiring is `active: false`.

const plan = z.object({
  name: z.string().trim().min(1).max(120),
  description: z.string().trim().max(500),
  price: z.string().trim().regex(/^\d{1,8}(\.\d{1,2})?$/),
  billing_interval: z.enum(['monthly', 'quarterly', 'half_yearly', 'yearly']),
});
const failed = (message: string): ActionResult => ({ok: false, message});

/** `id` is undefined for a new plan. */
export async function savePlan(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'plans', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  if ((id !== undefined && !z.uuid().safeParse(id).success) || !(form instanceof FormData)) return failed('Invalid request.');
  const parsed = plan.safeParse(Object.fromEntries(form));
  if (!parsed.success) return failed('Check all fields. The price is a number such as 1499 or 0.');
  // A new plan is always on offer; only an edit can retire or restore one.
  const values = id === undefined ? parsed.data : {...parsed.data, active: form.get('active') !== 'false'};
  let status: number;
  try {
    const response = await backend(mod.endpoint, {
      method: id === undefined ? 'POST' : 'PATCH',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({id, values}),
    });
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: id === undefined ? 'Plan added.' : 'Plan saved.'};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This plan was not found. Reload the page.');
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}
