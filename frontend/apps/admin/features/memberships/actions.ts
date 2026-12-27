'use server';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {sendVersion} from '../rewards/send-version';

const amount = z.string().trim().regex(/^\d{1,8}(\.\d{1,2})?$/);
const plan = z.object({
  price: amount,
  credit_value: amount,
  duration_months: z.string().trim().regex(/^\d{1,3}$/).transform(Number).pipe(z.number().min(1).max(120)),
});

/** `id` is undefined for a new draft. */
export async function savePlan(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const parsed = form instanceof FormData ? plan.safeParse(Object.fromEntries(form)) : undefined;
  return sendVersion('memberships', {
    id,
    method: id === undefined ? 'POST' : 'PATCH',
    values: parsed?.data,
    done: 'Draft saved.',
    invalid: 'Check all fields. Amounts are numbers such as 399 or 0; the duration is 1 to 120 months.',
  });
}

export async function activatePlan(id: string, _previous: ActionResult): Promise<ActionResult> {
  return sendVersion('memberships', {id, method: 'POST', values: null, activate: true, done: 'Plan activated.'});
}

export async function deletePlan(id: string, _previous: ActionResult): Promise<ActionResult> {
  return sendVersion('memberships', {id, method: 'DELETE', values: null, done: 'Draft deleted.'});
}
