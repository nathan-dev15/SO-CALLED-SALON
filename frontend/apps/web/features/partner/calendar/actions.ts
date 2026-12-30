'use server';
import {z} from 'zod';
import {getSession} from '../../../lib/session';
import {authorize} from '../../management/repository';
import type {BoardResult} from './model';
import {readBoard, SIGNED_OUT} from './repository';

/** Loads other dates for the calendar. The argument is whatever the caller sent. */
export async function loadBoard(from: unknown): Promise<BoardResult> {
  // `authorize` answers "not found" to an expired sign-in too, which would replace the calendar.
  if (!(await getSession())) return SIGNED_OUT;
  const {token} = await authorize('TENANT_ADMIN', 'calendar');
  const date = z.iso.date().safeParse(from);
  return date.success ? readBoard(token, date.data) : {ok: false, message: 'Invalid request.'};
}
