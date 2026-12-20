'use client';
import {useActionState, useEffect, useRef} from 'react';
import {deleteOwnAccount, type DeleteState} from './delete-account';

export type AccountKind = 'CUSTOMER' | 'TENANT_ADMIN' | 'STYLIST';

const consequences: Record<AccountKind, string> = {
  CUSTOMER:
    'Your upcoming bookings are cancelled and your personal details are erased. Past appointments stay with the salon without your name.',
  TENANT_ADMIN:
    'Your salon is closed and hidden from customers, every upcoming booking is cancelled and each customer is emailed. Your personal details are erased.',
  STYLIST:
    'You leave this salon, your upcoming bookings are cancelled and each customer is emailed. Your personal details are erased.',
};

const initial: DeleteState = {status: 'idle', message: ''};
const word = 'DELETE';

/** A button that opens a confirmation dialog; the account is closed only after the word DELETE is typed. */
export function DeleteAccountPanel({kind}: {kind: AccountKind}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [state, action, pending] = useActionState(deleteOwnAccount, initial);
  // An error keeps the dialog open so that it is read where the action was taken.
  useEffect(() => {
    if (state.status === 'error' && dialog.current && !dialog.current.open) dialog.current.showModal?.();
  }, [state]);
  return (
    <section aria-labelledby="delete-account-heading" className="mt-10 grid max-w-xl gap-3 rounded-xl border border-red-300 p-4">
      <h2 id="delete-account-heading" className="text-xl font-bold">Close my account</h2>
      <p>{consequences[kind]} This cannot be undone.</p>
      <button type="button" className="min-h-11 w-fit rounded border border-red-700 px-4 py-2 font-bold text-red-800" onClick={() => dialog.current?.showModal()}>
        Close my account…
      </button>
      <dialog ref={dialog} aria-labelledby="delete-dialog-title" className="max-w-md rounded-xl p-5">
        <form action={action} className="grid gap-3">
          <h3 id="delete-dialog-title" className="text-lg font-bold">Close your account for good?</h3>
          <p>{consequences[kind]}</p>
          <label>Type {word} to confirm
            <input name="confirmation" autoComplete="off" required pattern={word} className="mt-1 block w-full rounded border p-3" />
          </label>
          <label>Your password
            <input name="password" type="password" autoComplete="current-password" required maxLength={128} className="mt-1 block w-full rounded border p-3" />
          </label>
          <p role="alert">{state.message}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" autoFocus className="min-h-11 rounded border px-4 py-2" onClick={() => dialog.current?.close()}>Keep my account</button>
            <button disabled={pending} className="min-h-11 rounded bg-red-800 px-4 py-2 font-bold text-white">{pending ? 'Closing…' : 'Close my account'}</button>
          </div>
        </form>
      </dialog>
    </section>
  );
}
