'use server';
import {cookies} from 'next/headers';
import {redirect} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
import {cookieName, validateToken} from './session';
// Invitation acceptance and password reset (BACKEND_API_DESIGN.md 8, Sprint 3 contract). Nothing here logs:
// the one-time token and the password must not reach any log.

export type AccountState = {status: 'idle' | 'done' | 'error' | 'invalid_link'; message: string};

const PASSWORD_LENGTH = {min: 12, max: 128};
/** 256 bits, URL-safe base64 without padding. */
const TOKEN = /^[A-Za-z0-9_-]{43}$/;

const done: AccountState = {status: 'done', message: ''};
const invalidLink: AccountState = {status: 'invalid_link', message: ''};
const error = (message: string): AccountState => ({status: 'error', message});
const tooMany = error('Too many attempts. Wait a few minutes and try again.');
const unavailable = error('The service is unavailable. Try again.');

const post = (endpoint: string, body: object) =>
  backend(endpoint, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});

// The answer must not depend on whether the address has an account.
export async function requestPasswordReset(_previous: AccountState, form: FormData): Promise<AccountState> {
  const email = z.email().max(254).safeParse(form instanceof FormData ? form.get('email') : null);
  if (!email.success) return error('Enter a valid email address.');
  try {
    const response = await post('PASSWORD_FORGOT_ENDPOINT', {email: email.data});
    if (response.ok) return done;
    return response.status === 429 ? tooMany : unavailable;
  } catch {
    return unavailable;
  }
}

export async function setNewPassword(kind: 'reset' | 'invitation', _previous: AccountState, form: FormData): Promise<AccountState> {
  // `kind` is a bound argument, so it comes from the browser like the form does.
  if ((kind !== 'reset' && kind !== 'invitation') || !(form instanceof FormData)) return error('Invalid request.');
  const token = form.get('token');
  if (typeof token !== 'string' || !TOKEN.test(token)) return invalidLink;
  const password = form.get('password');
  // Counted in characters, as the backend counts them, not in UTF-16 units.
  const length = typeof password === 'string' ? [...password].length : 0;
  if (length < PASSWORD_LENGTH.min || length > PASSWORD_LENGTH.max) return error('Use a password of 12 to 128 characters.');
  if (form.get('confirm') !== password) return error('The passwords do not match.');
  try {
    const response = await post(kind === 'reset' ? 'PASSWORD_RESET_ENDPOINT' : 'INVITATION_ACCEPT_ENDPOINT', {token, password});
    if (response.ok) return done;
    if (response.status === 429) return tooMany;
    if (response.status === 422) {
      const body = await response.json().catch(() => null);
      return body?.error?.code === 'invalid_link' ? invalidLink : error('The password was not accepted. Choose another one.');
    }
    if (response.status === 409 && kind === 'invitation') {
      return error('This account is already active at another salon, so the invitation cannot be accepted.');
    }
    return unavailable;
  } catch {
    return unavailable;
  }
}

// Email verification (BOOKING_API_PREP.md F6). The link token is read from the address fragment by the page and
// sent here in the form; it is validated for shape, used once and never logged.
const VERIFY_TOKEN = /^[A-Za-z0-9_-]{16,256}$/;

export async function verifyEmail(_previous: AccountState, form: FormData): Promise<AccountState> {
  if (!(form instanceof FormData)) return error('Invalid request.');
  const token = form.get('token');
  if (typeof token !== 'string' || !VERIFY_TOKEN.test(token)) return invalidLink;
  try {
    const response = await post('EMAIL_VERIFY_ENDPOINT', {token});
    if (response.ok) return done;
    if (response.status === 429) return tooMany;
    // 422 is a bad, used or expired token.
    return response.status === 422 ? invalidLink : unavailable;
  } catch {
    return unavailable;
  }
}

// Always the same answer, so the page cannot be used to learn which addresses have accounts.
export async function resendVerification(_previous: AccountState, form: FormData): Promise<AccountState> {
  const email = z.email().max(254).safeParse(form instanceof FormData ? form.get('email') : null);
  if (!email.success) return error('Enter a valid email address.');
  try {
    const response = await post('EMAIL_RESEND_ENDPOINT', {email: email.data});
    if (response.ok) return done;
    return response.status === 429 ? tooMany : unavailable;
  } catch {
    return unavailable;
  }
}

// Replacing the temporary password an owner was given. Every session ends, so they sign in again with the new one.
export async function changeTemporaryPassword(_previous: AccountState, form: FormData): Promise<AccountState> {
  if (!(form instanceof FormData)) return error('Invalid request.');
  const current = form.get('current_password');
  const password = form.get('password');
  if (typeof current !== 'string' || !current || current.length > 256) return error('Enter your temporary password.');
  const length = typeof password === 'string' ? [...password].length : 0;
  if (length < PASSWORD_LENGTH.min || length > PASSWORD_LENGTH.max) return error('Use a password of 12 to 128 characters.');
  if (form.get('confirm') !== password) return error('The passwords do not match.');
  const jar = await cookies();
  const token = jar.get(cookieName)?.value;
  const session = token ? await validateToken(token) : null;
  if (!session) return error('Your session has ended. Sign in again.');
  try {
    const response = await backend('PASSWORD_CHANGE_ENDPOINT', {method: 'POST', headers: {'Content-Type': 'application/json', Authorization: `Bearer ${token}`}, body: JSON.stringify({current_password: current, new_password: password})});
    if (response.status === 429) return tooMany;
    if (response.status === 422) {
      const code = (await response.json().catch(() => null))?.error?.code;
      if (code === 'wrong_credentials') return error('The temporary password is not correct.');
      if (code === 'same_password') return error('Choose a password different from the temporary one.');
      return error('The password was not accepted. Choose another one.');
    }
    if (!response.ok) return unavailable;
  } catch {
    return unavailable;
  }
  jar.delete(cookieName);
  redirect(session.role === 'TENANT_ADMIN' || session.role === 'BRANCH' ? '/partner/login?changed=1' : session.role === 'STYLIST' ? '/stylist/login' : '/login');
}
