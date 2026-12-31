import 'server-only';
import {z} from 'zod';
import {backend} from '../../../lib/backend';
import {addDays, type DateKey} from '../calendar/dates';
import {availabilityResponse, toData, type Failure, type LoadResult} from './model';

/** Typed client for the availability routes. Callers check the session and the permission before they call it. */
const ENDPOINT = 'TENANT_ADMIN_AVAILABILITY_PATH';

export const SIGNED_OUT: Failure = {ok: false, signIn: true, status: 401, message: 'We could not confirm your sign-in. What you typed is still here.'};

// The message is chosen here by status; the backend's own text is not shown.
function refusal(status: number): Failure {
  if (status === 401) return SIGNED_OUT;
  const message = status === 403 ? 'You do not have permission to do this.'
    : status === 404 ? 'This stylist or service could not be found. Reload the page.'
    : status === 409 ? 'This was changed somewhere else, or an appointment no longer fits. Nothing was saved.'
    : status === 422 ? 'The server did not accept these details. Check them and try again.'
    : status === 429 ? 'Too many requests. Wait a minute and try again.'
    : 'The service is unavailable. Try again in a moment.';
  return {ok: false, status, message};
}

const errorBody = z.object({error: z.object({code: z.string()})});
async function refused(response: Response): Promise<Failure> {
  const body = errorBody.safeParse(await response.json().catch(() => null));
  return {...refusal(response.status), ...(body.success ? {code: body.data.error.code} : {})};
}

export async function send<T>(token: string, schema: z.ZodType<T>, method: string, suffix: string, body?: unknown, query?: Record<string, string>): Promise<{ok: true; data: T} | Failure> {
  try {
    const headers = {Authorization: `Bearer ${token}`, ...(body === undefined ? {} : {'Content-Type': 'application/json'})};
    const response = await backend(ENDPOINT, {method, headers, ...(body === undefined ? {} : {body: JSON.stringify(body)})}, query, suffix);
    return response.ok ? {ok: true, data: schema.parse(await response.json())} : await refused(response);
  } catch {
    return refusal(0);
  }
}

/** Reads 62 days, the most allowed, from a first day on. */
export async function readAvailability(token: string, from: DateKey): Promise<LoadResult> {
  const to = addDays(from, 61);
  const read = await send(token, availabilityResponse, 'GET', '', undefined, {from, to});
  if (read.ok) return {ok: true, data: toData(read.data), from, to};
  return read.status === 401 || read.status === 429 ? read : {...read, message: read.status === 403 ? 'You do not have permission to see availability.' : 'Availability could not be loaded.'};
}
