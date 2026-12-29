'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import type {ActionResult} from '@salon/ui';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// GST service codes are configuration: nothing here calculates or charges GST. One dedicated action per
// shape, following features/categories and features/fees, because the generic editor cannot carry booleans.

const code = z.string().trim().regex(/^\d{6}$/);
const name = z.string().trim().min(1).max(120);
const description = z.string().trim().max(500);
const rate = z
  .string()
  .trim()
  .regex(/^\d{1,3}(\.\d{1,2})?$/)
  .refine((value) => Number(value) <= 100, 'A rate is between 0 and 100.');
const usedFor = z.enum(['salon_service', 'platform_fee']);
const itc = z.enum(['yes', 'no']);
const fields = z.object({code, name, description: description.optional(), rate, used_for: usedFor, itc});

const failed = (message: string): ActionResult => ({ok: false, message});
const validId = (id: unknown) => z.uuid().safeParse(id).success;

type CodeValues = {code: string; name: string; rate: string; used_for: string; itc_allowed: boolean; description?: string};

/** The drawer fields, validated and mapped to the API shape (`itc` → boolean). Undefined when invalid. */
function fromForm(form: FormData): CodeValues | undefined {
  const parsed = fields.safeParse(Object.fromEntries(form));
  if (!parsed.success) return undefined;
  const {itc: allowed, description: desc, ...rest} = parsed.data;
  const values: CodeValues = {...rest, itc_allowed: allowed === 'yes'};
  if (desc) values.description = desc;
  return values;
}

async function writer() {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'gst-codes', true);
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return {endpoint: mod.endpoint, token};
}
type Writer = Awaited<ReturnType<typeof writer>>;

const IN_USE = 'This code is used by a category. Choose another code for that category first.';
const refusal = z.object({error: z.object({code: z.string()})});

/** The API's error code: an edit answers 409 both for a duplicate number and for a code in use. */
async function refusalCode(response: Response): Promise<string | undefined> {
  const parsed = refusal.safeParse(await response.json().catch(() => null));
  return parsed.success ? parsed.data.error.code : undefined;
}

async function send(who: Writer, method: string, body: unknown, suffix: string, done: string, conflict: string): Promise<ActionResult> {
  let status: number;
  try {
    const response = await backend(
      who.endpoint,
      {
        method,
        headers: {Authorization: `Bearer ${who.token}`, ...(body === undefined ? {} : {'Content-Type': 'application/json'})},
        ...(body === undefined ? {} : {body: JSON.stringify(body)}),
      },
      {},
      suffix,
    );
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: done};
    }
    status = response.status;
    if (status === 409 && (await refusalCode(response)) === 'gst_code_in_use') return failed(IN_USE);
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This GST code was not found. Reload the page.');
  if (status === 409) return failed(conflict);
  if (status === 422) return failed('The backend refused these values. Check each field.');
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

const DUPLICATE = 'A GST code with that number already exists.';

export async function createGstCode(_previous: ActionResult, form: FormData): Promise<ActionResult> {
  const who = await writer();
  if (!(form instanceof FormData)) return failed('Invalid request.');
  const values = fromForm(form);
  if (!values) return failed('Check all fields.');
  return send(who, 'POST', {values}, '', 'GST code added.', DUPLICATE);
}

export async function editGstCode(id: string, _previous: ActionResult, form: FormData): Promise<ActionResult> {
  const who = await writer();
  if (!validId(id) || !(form instanceof FormData)) return failed('Invalid request.');
  const values = fromForm(form);
  if (!values) return failed('Check all fields.');
  // On edit the description is always sent, so an edit can clear it; a new code omits an empty one.
  return send(who, 'PATCH', {id, values: {...values, description: values.description ?? ''}}, '', 'GST code updated.', DUPLICATE);
}

export async function setGstCodeActive(id: string, active: boolean, _previous: ActionResult): Promise<ActionResult> {
  const who = await writer();
  if (!validId(id) || typeof active !== 'boolean') return failed('Invalid request.');
  return send(who, 'PATCH', {id, values: {active}}, '', active ? 'GST code restored.' : 'GST code retired.', 'This code could not be changed. Reload the page.');
}

export async function deleteGstCode(id: string, _previous: ActionResult): Promise<ActionResult> {
  const who = await writer();
  if (!validId(id)) return failed('Invalid request.');
  return send(who, 'DELETE', undefined, `/${id}`, 'GST code deleted.', 'This code is used by a category and cannot be deleted.');
}
