'use server';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import {getSession} from '../../../lib/session';
import {authorize} from '../../management/repository';
import {CHECK_FIELDS, checkChanges, checkNew, type SaveResult} from './model';
import {writeService} from './repository';

// Every argument is whatever the caller sent.
const refused = (message: string, errors?: SaveResult['errors']): SaveResult => ({ok: false, message, ...(errors ? {errors} : {})});
const TAKEN = 'You already have a service with this name.';
const TAKEN_INACTIVE = 'A deactivated service has this name. Activate that one instead.';

// The message is chosen here by code and status; the backend's own text is not shown.
function wordRefusal({status, code}: {status: number; code?: string}): SaveResult {
  if (code === 'service_name_inactive') return refused(CHECK_FIELDS, {name: TAKEN_INACTIVE});
  if (status === 409) return refused(CHECK_FIELDS, {name: TAKEN});
  if (status === 422) return refused('These details were not accepted. A category or stylist may have changed: reload the page and try again.');
  if (status === 401) return refused('Your session has ended. Sign in again.');
  if (status === 403) return refused('You do not have permission to save this.');
  if (status === 404) return refused('This service could not be found. Reload the page.');
  if (status === 429) return refused('Too many requests. Wait a moment and try again.');
  return refused('The service is unavailable. Try again in a moment.');
}

/** The owner's token, or `null` when the sign-in has expired. */
async function owner(): Promise<string | null> {
  // `authorize` answers "not found" to an expired sign-in too, which would replace the form and lose what was typed.
  if (!(await getSession())) return null;
  return (await authorize('TENANT_ADMIN', 'services', true)).token;
}

async function write(method: 'POST' | 'PATCH', body: object, saved: string, token: string): Promise<SaveResult> {
  const refusal = await writeService(token, method, body);
  if (refusal) return wordRefusal(refusal);
  revalidatePath('/partner', 'layout');
  return {ok: true, message: saved};
}

export async function addService(input: unknown): Promise<SaveResult> {
  const token = await owner();
  if (!token) return wordRefusal({status: 401});
  const checked = checkNew(input);
  return checked.ok ? write('POST', {values: checked.values}, 'Service added.', token) : refused(CHECK_FIELDS, checked.errors);
}

export async function saveService(id: unknown, input: unknown): Promise<SaveResult> {
  const token = await owner();
  if (!token) return wordRefusal({status: 401});
  const checked = checkChanges(input);
  if (!checked.ok) return refused(CHECK_FIELDS, checked.errors);
  const service = z.guid().safeParse(id);
  if (!service.success || !Object.keys(checked.values).length) return refused('Invalid request.');
  return write('PATCH', {id: service.data, values: checked.values}, 'Service saved.', token);
}

export async function setServiceActive(id: unknown, active: unknown): Promise<SaveResult> {
  const token = await owner();
  if (!token) return wordRefusal({status: 401});
  const input = z.object({id: z.guid(), active: z.boolean()}).safeParse({id, active});
  if (!input.success) return refused('Invalid request.');
  return write('PATCH', {id: input.data.id, values: {active: input.data.active}}, input.data.active ? 'Service activated.' : 'Service deactivated.', token);
}
