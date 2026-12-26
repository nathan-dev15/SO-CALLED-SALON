'use client';
import {startTransition, useActionState, useState, type ChangeEvent, type FormEvent, type ReactNode} from 'react';
import {useRouter} from 'next/navigation';
import {completeUpload, presignUpload} from '../uploads/actions';
import {performUpload} from '../uploads/upload-client';
import {changePassword, saveProfile, setPicture, type AccountResult} from './actions';

export type AccountDetails = {email: string; name: string; phone: string; picture_upload_id: string | null};
const initial: AccountResult = {ok: false, message: ''};
const card = 'grid max-w-xl content-start gap-3 rounded-xl border border-[color:var(--line)] bg-[color:var(--white)] p-5';
const field = 'ui-chip w-full';

function Form({title, action, submit, children}: {title: string; action: (previous: AccountResult, form: FormData) => Promise<AccountResult>; submit: string; children: ReactNode}) {
  const [result, send, pending] = useActionState(action, initial);
  // Submitting here, not through `action`, keeps the typed values when the server refuses them.
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => send(data));
  };
  return (
    <form action={send} onSubmit={onSubmit} aria-label={title} className={card}>
      <h2 className="ui-display text-xl font-bold">{title}</h2>
      {children}
      <button disabled={pending} className="ui-btn ui-btn-primary justify-self-start">{pending ? 'Saving…' : submit}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}

function PictureCard({current}: {current: string | null}) {
  const router = useRouter();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const save = async (id: string | null) => {
    const result = await setPicture(id);
    setMessage(result.message);
    if (result.ok) router.refresh();
  };
  const choose = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setMessage('Uploading…');
    const uploaded = await performUpload(file, {presign: presignUpload, complete: completeUpload});
    if (uploaded.ok) await save(uploaded.data.id);
    else setMessage(uploaded.error);
    setBusy(false);
  };
  return (
    <section aria-label="Profile picture" className={card}>
      <h2 className="ui-display text-xl font-bold">Profile picture</h2>
      {current
        ? <img src={`/public/uploads/${current}`} alt="Your profile picture" width={96} height={96} className="h-24 w-24 rounded-full object-cover" />
        : <p className="ui-muted">No picture yet.</p>}
      <label className="grid gap-1 text-sm font-bold">Choose a JPEG or PNG, up to 5 MB
        <input type="file" accept="image/jpeg,image/png" disabled={busy} onChange={choose} />
      </label>
      {current && <button type="button" className="ui-btn ui-btn-outline justify-self-start" onClick={() => save(null)}>Remove picture</button>}
      <p role="status">{message}</p>
    </section>
  );
}

export function AccountSettings({account}: {account: AccountDetails}) {
  return (
    <div className="grid gap-5">
      <PictureCard current={account.picture_upload_id} />
      <Form title="Edit profile" action={saveProfile} submit="Save profile">
        <p className="ui-muted">Sign-in email: {account.email}</p>
        <label className="grid gap-1 text-sm">Name<input name="name" required maxLength={120} defaultValue={account.name} className={field} /></label>
        <label className="grid gap-1 text-sm">Phone<input name="phone" type="tel" maxLength={20} defaultValue={account.phone} className={field} /></label>
      </Form>
      <Form title="Change password" action={changePassword} submit="Change password">
        <label className="grid gap-1 text-sm">Current password<input name="current_password" type="password" required autoComplete="current-password" className={field} /></label>
        <label className="grid gap-1 text-sm">New password (at least 12 characters)<input name="new_password" type="password" required minLength={12} maxLength={128} autoComplete="new-password" className={field} /></label>
        <label className="grid gap-1 text-sm">New password again<input name="confirm_password" type="password" required minLength={12} maxLength={128} autoComplete="new-password" className={field} /></label>
        <label className="grid gap-1 text-sm">Authenticator code<input name="otp" required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoComplete="one-time-code" className={field} /></label>
      </Form>
    </div>
  );
}
