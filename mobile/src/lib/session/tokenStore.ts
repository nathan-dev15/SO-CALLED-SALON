/**
 * The opaque Bearer token's only home on the device: Expo SecureStore, under one key.
 *
 * This is the SecureStore-backed persistence the `SessionStore` (see `./types`) is built on.
 * It is deliberately the *whole* of the device's token handling and nothing more: it knows
 * how to save, read and clear a token, and it is decision-independent — it does not change
 * whichever way gap B3 (the session-refresh question) is answered, because a saved opaque
 * token is persisted the same way whether or not a refresh route ever exists.
 *
 * Hard rules this module enforces, per the session contract in `./types`:
 *  - The token is written to Expo SecureStore only, under one key. It is never placed in
 *    AsyncStorage, never logged, and never returned to a component.
 *  - There is exactly one key, so `clearToken()` is a complete sign-out of the credential.
 */

import * as SecureStore from 'expo-secure-store';

/**
 * The single SecureStore key. SecureStore keys are limited to `[A-Za-z0-9._-]`; this one
 * stays within that set. It is intentionally the only key the app writes a secret under.
 */
export const TOKEN_KEY = 'socalledsalon.session.token';

/** Saves (or overwrites) the opaque Bearer token. Never logs the value. */
export async function saveToken(token: string): Promise<void> {
  if (token === '') {
    // An empty string is not a credential; storing it would let a blank token masquerade as
    // a signed-in session. Clearing is the honest action.
    await clearToken();
    return;
  }
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

/** Reads the stored token, or null when none is stored (first launch, or after sign-out). */
export async function readToken(): Promise<string | null> {
  const value = await SecureStore.getItemAsync(TOKEN_KEY);
  return value === undefined ? null : value;
}

/** Removes the token. Idempotent: clearing an already-empty store is not an error. */
export async function clearToken(): Promise<void> {
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}
