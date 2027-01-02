'use server';
import {cookies} from 'next/headers';
import {redirect} from 'next/navigation';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {cookieName, getSession} from '../../lib/session';

// Closing one's own account (Sprint 6, S6-T3). The account is always the session's own: the caller sends no id,
// and the backend endpoint is chosen here from the session's role, never from the browser.

export type DeleteState = {status: 'idle' | 'error'; message: string};

/** What the backend accepts: an explicit `confirm: true` and the password again, nothing else. */
const deletionBody = z.strictObject({confirm: z.literal(true), password: z.string().min(1).max(128)});

/** The word a person types to confirm. Compared here as well as in the dialog, so the dialog is not the only guard. */
const CONFIRM_WORD = 'DELETE';

const endpoints = {
  CUSTOMER: 'ACCOUNT_DELETE_PATH',
  TENANT_ADMIN: 'PARTNER_ACCOUNT_DELETE_PATH',
  STYLIST: 'STYLIST_ACCOUNT_DELETE_PATH',
} as const;

const error = (message: string): DeleteState => ({status: 'error', message});

export async function deleteOwnAccount(_previous: DeleteState, form: FormData): Promise<DeleteState> {
  if (!(form instanceof FormData) || form.get('confirmation') !== CONFIRM_WORD) return error(`Type ${CONFIRM_WORD} to confirm.`);
  const password = form.get('password');
  if (typeof password !== 'string' || password === '') return error('Enter your password to confirm.');
  const jar = await cookies();
  const token = jar.get(cookieName)?.value;
  const session = token ? await getSession() : null;
  if (!token || !session) return error('Your session has ended. Sign in again.');
  // A branch sign-in belongs to the salon: the owner removes it.
  if (session.role === 'SUPER_ADMIN' || session.role === 'BRANCH') return error('This account cannot be closed here.');
  try {
    const response = await backend(endpoints[session.role], {
      method: 'DELETE',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify(deletionBody.parse({confirm: true, password})),
    });
    if (response.status === 204) {
      // The backend has ended every session of this account; the cookie only remains in the browser.
      jar.delete(cookieName);
    } else if (response.status === 401) return error('Your session has ended. Sign in again.');
    else if (response.status === 403) return error('The password is not correct, or you do not have permission to close this account.');
    else if (response.status === 409) return error('Close your salon or leave it as a stylist before deleting this account.');
    else if (response.status === 429) return error('Too many requests. Wait a moment and try again.');
    else return error('The account could not be closed. Nothing was changed. Try again.');
  } catch {
    return error('Service unavailable. Nothing was changed.');
  }
  redirect('/?account=closed');
}
