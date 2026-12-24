/**
 * The session contract Kavya and Manoj build against.
 *
 * Hard rules, enforced inside the store and not open to a screen:
 *  - The token is written to Expo SecureStore only, under one key. It is never placed in
 *    AsyncStorage, never logged, never put in an error message, and never passed to a
 *    component. A screen reads `SessionState`, which contains no token.
 *  - `signOut` clears SecureStore *and* the whole query cache in the same call, so a second
 *    account can never see the first account's data.
 *  - There is no `refresh()`. There is no refresh endpoint (gap B3); the mechanism is
 *    Rahul's decision, expected M1 day 5. See `expiry.ts` for what ships meanwhile. When an
 *    answer lands it changes this file and the store — no screen changes either way.
 */

import type { ApiResult } from '@/lib/api/client';
import type { Role } from '@/lib/schemas/common';

export type { Role };

export interface Session {
  readonly role: Role;
  readonly permissions: readonly string[];
  readonly displayName: string | null;
  /** Only ever set for a STYLIST; null for every other role. */
  readonly salonStatus: 'active' | 'suspended' | null;
  /** Epoch ms, computed once from the login response's `expires_in`. */
  readonly expiresAt: number;
}

export type SignedOutReason = 'initial' | 'userAction' | 'expired' | 'revoked';

export type SessionState =
  /** Reading SecureStore on launch. Render a splash, never a sign-in screen. */
  | { readonly status: 'loading' }
  | { readonly status: 'signedOut'; readonly reason: SignedOutReason }
  | { readonly status: 'signedIn'; readonly session: Session };

export interface SignInInput {
  readonly email: string;
  readonly password: string;
}

export interface SessionStore {
  /** Synchronous read for render. Never returns a token. */
  getState(): SessionState;
  subscribe(listener: (state: SessionState) => void): () => void;

  /** `POST /api/v1/auth/login`, then `GET /api/v1/session`. */
  signIn(input: SignInInput): Promise<ApiResult<Session>>;
  /** `GET /api/v1/session` against a token already in SecureStore. */
  restore(): Promise<SessionState>;
  /** `POST /api/v1/auth/logout`, then clear SecureStore and the whole query cache. */
  signOut(reason?: Exclude<SignedOutReason, 'initial'>): Promise<void>;

  /** Seconds until `expiresAt`, floored at 0. Drives the pre-emptive re-auth prompt. */
  secondsRemaining(): number;
}

/** The permission strings are the backend's; the device never decides what a role may do. */
export function hasPermission(state: SessionState, permission: string): boolean {
  return state.status === 'signedIn' && state.session.permissions.includes(permission);
}

export function sessionRole(state: SessionState): Role | null {
  return state.status === 'signedIn' ? state.session.role : null;
}
