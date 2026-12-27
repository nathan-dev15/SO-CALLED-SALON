'use server';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {sendVersion} from './send-version';

const whole = (min: number, max: number) => z.string().trim().regex(/^\d{1,7}$/).transform(Number).pipe(z.number().min(min).max(max));
const policy = z.object({
  joining_points: whole(0, 1_000_000),
  max_redemption: whole(0, 1_000_000),
  point_value: z.string().trim().regex(/^\d{1,8}(\.\d{1,2})?$/).refine((value) => Number(value) > 0),
  validity_days: whole(1, 36_500),
});

/** `id` is undefined for a new draft. */
export async function savePolicy(id: string | undefined, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const parsed = form instanceof FormData ? policy.safeParse(Object.fromEntries(form)) : undefined;
  return sendVersion('rewards', {
    id,
    method: id === undefined ? 'POST' : 'PATCH',
    values: parsed?.data,
    done: 'Draft saved.',
    invalid: 'Check all fields. Points and days are whole numbers; days and point value are above 0.',
  });
}

export async function activatePolicy(id: string, _previous: ActionResult): Promise<ActionResult> {
  return sendVersion('rewards', {id, method: 'POST', values: null, activate: true, done: 'Policy activated.'});
}

export async function deletePolicy(id: string, _previous: ActionResult): Promise<ActionResult> {
  return sendVersion('rewards', {id, method: 'DELETE', values: null, done: 'Draft deleted.'});
}
