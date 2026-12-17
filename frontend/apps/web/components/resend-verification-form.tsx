'use client';
import Link from 'next/link';
import {useActionState, type FormEvent} from 'react';
import {resendVerification, type AccountState} from '../lib/account-actions';

// React resets the form after its action. The submitted email becomes the reset value, so a retry keeps it.
function keepEmail(event: FormEvent<HTMLFormElement>) {
  const email = event.currentTarget.elements.namedItem('email') as HTMLInputElement;
  email.defaultValue = email.value;
}

const initial: AccountState = {status: 'idle', message: ''};

export function ResendVerificationForm() {
  const [state, action, pending] = useActionState(resendVerification, initial);
  if (state.status === 'done') {
    return (
      <div role="status" className="grid gap-3">
        <p>If that address has an account that is not verified yet, we have sent it a new link. Check your inbox and spam folder.</p>
        <Link className="tap underline" href="/login">Back to sign in</Link>
      </div>
    );
  }
  return (
    <form action={action} onSubmit={keepEmail} className="grid gap-4">
      <label>Email<input name="email" type="email" autoComplete="username" required className="block w-full rounded border p-3" /></label>
      <p role="alert">{state.message}</p>
      <button disabled={pending} className="rounded bg-[#d9f76e] p-3 font-bold max-md:min-h-11">{pending ? 'Sending…' : 'Send verification email'}</button>
    </form>
  );
}
