import 'server-only';
import {backend} from '../../../lib/backend';
import {loadedUntil, toSalonTime, type DateKey} from './dates';
import {boardResponse, toBoard, type BoardResult} from './model';

export const SIGNED_OUT = {ok: false, signIn: true, message: 'We could not confirm your sign-in.'} as const;
const unavailable = {ok: false, message: 'The calendar could not be loaded.'} as const;

/** Reads the board from a first day on. Callers check the session and the permission before they call it. */
export async function readBoard(token: string, from: DateKey): Promise<BoardResult> {
  const to = loadedUntil(from);
  try {
    const response = await backend('TENANT_ADMIN_CALENDAR_BOARD_PATH', {headers: {Authorization: `Bearer ${token}`}}, {from, to});
    if (response.status === 401) return SIGNED_OUT;
    if (response.status === 403) return {ok: false, message: 'You do not have permission to see the calendar.'};
    if (!response.ok) return unavailable;
    return {ok: true, board: toBoard(boardResponse.parse(await response.json())), from, to, today: toSalonTime(Date.now()).date};
  } catch {
    return unavailable;
  }
}
