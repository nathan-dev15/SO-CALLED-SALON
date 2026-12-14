'use client';
import {useActionState, type FormEvent} from 'react';
import {requestPasswordReset, type AccountState} from '../lib/account-actions';

// React resets the form after its action. The submitted email becomes the reset value, so a retry keeps it.
function keepEmail(event: FormEvent<HTMLFormElement>) {
  const email = event.currentTarget.elements.namedItem('email') as HTMLInputElement;
  email.defaultValue = email.value;
}

const initial: AccountState = {status: 'idle', message: ''};

export function ForgotPasswordForm() {
  const [state, action, pending] = useActionState(requestPasswordReset, initial);
  if (state.status === 'done') {
    return <p role="status">If an account exists for that address, we have sent it a link to reset the password. Check your inbox and spam folder.</p>;
  }
  return (
    <form action={action} onSubmit={keepEmail} className="grid gap-4">
      <label>Email<input name="email" type="email" autoComplete="username" required className="block w-full rounded border p-3" /></label>
      <p role="alert">{state.message}</p>
      <button disabled={pending} className="rounded bg-[#d9f76e] p-3 font-bold">{pending ? 'Sending…' : 'Send reset link'}</button>
    </form>
  );
}
