'use client';
import Link from 'next/link';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent} from 'react';
import {setNewPassword, type AccountState} from '../lib/account-actions';

const field = 'block w-full rounded border p-3';

/**
 * Reads the one-time token from the address fragment and removes it from the address bar.
 * `undefined` until the fragment has been read, `null` when it holds no usable token.
 */
function useLinkToken() {
  const found = useRef<string | null | undefined>(undefined);
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    if (found.current === undefined) {
      const value = new URLSearchParams(window.location.hash.slice(1)).get('token');
      found.current = value && /^[A-Za-z0-9_-]{43}$/.test(value) ? value : null;
    }
    // Deferred: the Next.js router starts tracking history calls in an effect that runs after this one.
    // Replacing the address earlier would let the router write the fragment back.
    const timer = setTimeout(() => {
      if (window.location.hash) window.history.replaceState(null, '', window.location.pathname + window.location.search);
      setToken(found.current);
    });
    return () => clearTimeout(timer);
  }, []);
  return token;
}

const initial: AccountState = {status: 'idle', message: ''};

/** The token stays in memory: it is never rendered, and travels to the server action inside the form data. */
export function NewPasswordForm({kind}: {kind: 'reset' | 'invitation'}) {
  const token = useLinkToken();
  const [state, submit, pending] = useActionState(setNewPassword.bind(null, kind), initial);

  if (state.status === 'done') {
    return (
      <div role="status" className="grid gap-3">
        <p>Your password is set. You can now sign in.</p>
        <Link className="tap underline" href="/partner/login">Salon owner sign in</Link>
        <Link className="tap underline" href="/stylist/login">Stylist sign in</Link>
      </div>
    );
  }
  if (token === undefined) return <p role="status">Checking your link…</p>;
  if (token === null || state.status === 'invalid_link') {
    return (
      <div role="alert" className="grid gap-3">
        <p>This link is invalid or has expired. If you reloaded this page, open the link from your email again.</p>
        {kind === 'reset' ? (
          <Link className="tap underline" href="/password/forgot">Request a new link</Link>
        ) : (
          <p>Ask the person who invited you to send a new invitation.</p>
        )}
      </div>
    );
  }

  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    data.set('token', token);
    startTransition(() => submit(data));
  };
  return (
    <form onSubmit={save} className="grid gap-4">
      <label>New password<input name="password" type="password" autoComplete="new-password" required minLength={12} className={field} /></label>
      <label>Repeat password<input name="confirm" type="password" autoComplete="new-password" required className={field} /></label>
      <p className="text-sm">Use 12 to 128 characters.</p>
      <p role="alert">{state.message}</p>
      <button disabled={pending} className="rounded bg-[#d9f76e] p-3 font-bold">{pending ? 'Saving…' : 'Set password'}</button>
    </form>
  );
}
