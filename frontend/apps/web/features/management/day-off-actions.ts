'use server';
import {revalidatePath} from 'next/cache';
import {messageFor, validateDayOff, type Outcome, type Scope} from './day-off-model';
import {addDayOff, removeDayOff} from './day-off';

// Server action arguments are whatever the caller sent, so the declared types are no guarantee.
const invalid: Outcome = {ok: false, message: 'Invalid request.'};
const scopeOf = (stylistId: unknown): Scope | null =>
  stylistId === undefined ? {kind: 'self'} : typeof stylistId === 'string' ? {kind: 'stylist', stylistId} : null;
const refresh = (scope: Scope) => revalidatePath(scope.kind === 'self' ? '/stylist/day-off' : '/partner/stylist-day-off');

export async function addDayOffAction(stylistId: string | undefined, date: string, note: string): Promise<Outcome> {
  const scope = scopeOf(stylistId);
  if (!scope) return invalid;
  const checked = validateDayOff(date, note);
  if (!checked.ok) return {ok: false, message: checked.message};
  const result = await addDayOff(scope, checked.value);
  if (!result.ok) return {ok: false, message: messageFor(result.failure, scope.kind === 'stylist')};
  refresh(scope);
  return {ok: true, message: 'Day off added.'};
}

export async function removeDayOffAction(stylistId: string | undefined, id: string): Promise<Outcome> {
  const scope = scopeOf(stylistId);
  if (!scope || typeof id !== 'string') return invalid;
  const result = await removeDayOff(scope, id);
  // A day off that is already gone is the state the person asked for.
  if (!result.ok && result.failure.kind !== 'not_found') return {ok: false, message: messageFor(result.failure, scope.kind === 'stylist')};
  refresh(scope);
  return {ok: true, message: 'Day off removed.'};
}
