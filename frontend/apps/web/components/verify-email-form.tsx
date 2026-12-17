'use client';
import Link from 'next/link';
import {startTransition, useActionState, type FormEvent} from 'react';
import {verifyEmail, type AccountState} from '../lib/account-actions';
import {useLinkToken} from './use-link-token';

const initial: AccountState = {status: 'idle', message: ''};
const shape = /^[A-Za-z0-9_-]{16,256}$/;

/** The token stays in memory: it is never rendered, and travels to the server action inside the form data. */
export function VerifyEmailForm() {
  const token = useLinkToken(shape);
  const [state, submit, pending] = useActionState(verifyEmail, initial);

  if (state.status === 'done') {
    return (
      <div role="status" className="grid gap-3">
        <p>Your email address is verified. You can now sign in.</p>
        <Link className="tap underline" href="/login">Sign in</Link>
      </div>
    );
  }
  if (token === undefined) return <p role="status">Checking your link…</p>;
  if (token === null || state.status === 'invalid_link') {
    return (
      <div role="alert" className="grid gap-3">
        <p>This link is invalid or has expired. If you reloaded this page, open the link from your email again.</p>
        <Link className="tap underline" href="/verify-email/resend">Send a new verification email</Link>
      </div>
    );
  }
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    data.set('token', token);
    startTransition(() => submit(data));
  };
  return (
    <form onSubmit={send} className="grid gap-4">
      <p>Confirm that this is your email address to finish creating your account.</p>
      <p role="alert">{state.message}</p>
      <button disabled={pending} className="rounded bg-[#d9f76e] p-3 font-bold max-md:min-h-11">{pending ? 'Verifying…' : 'Verify email'}</button>
    </form>
  );
}
