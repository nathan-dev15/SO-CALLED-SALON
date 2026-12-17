import 'server-only';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {authorize} from './repository';
import {dayOffList, failureFor, type DayOff, type Failure, type Scope} from './day-off-model';

/** Typed client for DAY_OFF_API.md. Every call re-checks the session role and permission. */
const guid = z.guid();
const recordId = /^[A-Za-z0-9_-]{1,64}$/;

export type Result<T> = {ok: true; value: T} | {ok: false; failure: Failure};

async function target(scope: Scope, write: boolean) {
  if (scope.kind === 'self') {
    const {mod, token} = await authorize('STYLIST', 'day-off', write);
    return {endpoint: mod.endpoint, token, suffix: ''};
  }
  if (!guid.safeParse(scope.stylistId).success) throw new Error('Invalid stylist');
  const {mod, token} = await authorize('TENANT_ADMIN', 'stylist-day-off', write);
  return {endpoint: mod.endpoint, token, suffix: `/${scope.stylistId}/day-off`};
}

async function call(scope: Scope, write: boolean, init: RequestInit, rowId?: string): Promise<Result<Response>> {
  let place;
  try {
    place = await target(scope, write);
  } catch (error) {
    // authorize() ends the request with a 404; anything else here is a bad stylist id.
    if (error instanceof Error && error.message === 'Invalid stylist') return {ok: false, failure: {kind: 'invalid'}};
    throw error;
  }
  try {
    const response = await backend(place.endpoint, {...init, headers: {Authorization: `Bearer ${place.token}`, ...(init.body ? {'Content-Type': 'application/json'} : {})}}, {}, place.suffix + (rowId ? `/${rowId}` : ''));
    if (response.ok) return {ok: true, value: response};
    return {ok: false, failure: failureFor(response.status, await response.json().catch(() => null))};
  } catch {
    return {ok: false, failure: {kind: 'unavailable'}};
  }
}

/** Upcoming days off, oldest first. `null` means the list could not be loaded. */
export async function listDayOff(scope: Scope): Promise<DayOff[] | null> {
  const result = await call(scope, false, {method: 'GET'});
  if (!result.ok) return null;
  const parsed = dayOffList.safeParse(await result.value.json().catch(() => null));
  return parsed.success ? parsed.data.rows.toSorted((a, b) => a.date.localeCompare(b.date)) : null;
}

export function addDayOff(scope: Scope, input: {date: string; note: string}) {
  return call(scope, true, {method: 'POST', body: JSON.stringify(input)});
}

export function removeDayOff(scope: Scope, id: string) {
  if (!recordId.test(id)) return Promise.resolve<Result<Response>>({ok: false, failure: {kind: 'invalid'}});
  return call(scope, true, {method: 'DELETE'}, id);
}
