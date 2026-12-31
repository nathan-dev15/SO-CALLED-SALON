'use server';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import {getSession} from '../../../lib/session';
import {authorize} from '../../management/repository';
import {CHECK_FIELDS, checkChanges, checkNew, importCheckResponse, importResultResponse, MAX_IMPORT_BYTES, refusalResponse, type ImportCheck, type SaveResult} from './model';
import {sendImport, writeService} from './repository';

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

// --- Excel bulk upload ---

export type PreviewResult = {ok: true; check: ImportCheck} | {ok: false; message: string};
export type ImportResult = {ok: true; message: string} | {ok: false; message: string};

const EXPIRED = 'Your session has ended. Sign in again.';
const BAD_FILE = 'Upload an .xlsx file of at most 2\u00A0MB.';
const NO_ANSWER = 'The service is unavailable. Try again in a moment.';
const IMPORT_MESSAGES: Record<string, string> = {
  import_not_xlsx: 'Upload an .xlsx file saved from the template.',
  import_empty: 'The file is empty.',
  import_too_large: 'The file is larger than 2\u00A0MB.',
  import_too_many_rows: 'The file has more than 500 services. Split it into smaller files.',
  import_wrong_header: 'The columns do not match the template. Download it again.',
  import_unreadable: 'The file could not be read as a spreadsheet.',
  import_has_problems: 'Some rows could not be added. Fix the marked rows and upload again.',
  import_no_rows: 'The file has no services to add.',
};

/** The uploaded file, if it is a non-empty blob within the size cap; otherwise `null`. */
function uploaded(form: FormData): Blob | null {
  const file = form.get('file');
  return file instanceof Blob && file.size > 0 && file.size <= MAX_IMPORT_BYTES ? file : null;
}

async function importRefusal(response: Response): Promise<string> {
  const parsed = refusalResponse.safeParse(await response.json().catch(() => null));
  const code = parsed.success ? parsed.data.error.code : undefined;
  if (code && IMPORT_MESSAGES[code]) return IMPORT_MESSAGES[code];
  if (response.status === 401) return EXPIRED;
  if (response.status === 403) return 'You do not have permission to do this.';
  if (response.status === 429) return 'Too many requests. Wait a moment and try again.';
  return NO_ANSWER;
}

export async function previewImport(form: FormData): Promise<PreviewResult> {
  const token = await owner();
  if (!token) return {ok: false, message: EXPIRED};
  const file = uploaded(form);
  if (!file) return {ok: false, message: BAD_FILE};
  const response = await sendImport(token, 'preview', file);
  if (!response) return {ok: false, message: NO_ANSWER};
  if (!response.ok) return {ok: false, message: await importRefusal(response)};
  const parsed = importCheckResponse.safeParse(await response.json().catch(() => null));
  return parsed.success ? {ok: true, check: parsed.data} : {ok: false, message: NO_ANSWER};
}

export async function commitImport(form: FormData): Promise<ImportResult> {
  const token = await owner();
  if (!token) return {ok: false, message: EXPIRED};
  const file = uploaded(form);
  if (!file) return {ok: false, message: BAD_FILE};
  const response = await sendImport(token, 'commit', file);
  if (!response) return {ok: false, message: NO_ANSWER};
  if (!response.ok) return {ok: false, message: await importRefusal(response)};
  const parsed = importResultResponse.safeParse(await response.json().catch(() => null));
  if (!parsed.success) return {ok: false, message: NO_ANSWER};
  revalidatePath('/partner', 'layout');
  const n = parsed.data.added;
  return {ok: true, message: `${n} service${n === 1 ? '' : 's'} added.`};
}
