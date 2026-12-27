'use client';
import {useSyncExternalStore} from 'react';

const never = () => () => {};

/** Said on the sign-in page after a temporary password was replaced. */
export function PasswordChangedNote() {
  const changed = useSyncExternalStore(never, () => new URLSearchParams(window.location.search).get('changed') === '1', () => false);
  return changed ? <p role="status" className="mb-4">Password changed. Sign in with the new one.</p> : null;
}
