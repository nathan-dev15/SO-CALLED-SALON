'use client';
import {startTransition, useActionState, type FormEvent} from 'react';
import {changeTemporaryPassword, type AccountState} from '../../lib/account-actions';

const field = 'block w-full rounded border p-3';
const initial: AccountState = {status: 'idle', message: ''};

export function ChangeTemporaryPassword() {
  const [state, submit, pending] = useActionState(changeTemporaryPassword, initial);
  // Submitting from onSubmit keeps what was typed when the change is refused.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  return (
    <form action={submit} onSubmit={save} className="grid gap-4">
      <label>Temporary password<input name="current_password" type="password" autoComplete="current-password" required className={field} /></label>
      <label>New password<input name="password" type="password" autoComplete="new-password" required minLength={12} className={field} /></label>
      <label>Repeat new password<input name="confirm" type="password" autoComplete="new-password" required className={field} /></label>
      <p className="text-sm">Use 12 to 128 characters.</p>
      <p role="alert">{state.message}</p>
      <button disabled={pending} className="rounded bg-[#d9f76e] p-3 font-bold">{pending ? 'Saving…' : 'Set new password'}</button>
    </form>
  );
}
