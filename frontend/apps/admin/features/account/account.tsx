'use client';
import {startTransition, useActionState, useState, type ChangeEvent, type FormEvent, type ReactNode} from 'react';
import {useRouter} from 'next/navigation';
import {completeUpload, presignUpload} from '../uploads/actions';
import {performUpload} from '../uploads/upload-client';
import {changePassword, saveProfile, setPicture, type AccountResult} from './actions';

export type AccountDetails = {email: string; name: string; phone: string; picture_upload_id: string | null};
const initial: AccountResult = {ok: false, message: ''};
const card = 'grid content-start gap-4 rounded-2xl border border-[color:var(--line)] bg-[color:var(--white)] p-6 max-md:p-4';
const field = 'ui-chip min-h-11 w-full font-normal';
const labelled = 'grid content-start gap-1.5 text-sm font-bold';
const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]!.toUpperCase()).join('') || '?';

function Notice({ok, message}: {ok: boolean; message: string}) {
  const tone = ok ? 'border-[#18754d] bg-[#eaf5ef] text-[#12583a]' : 'border-[#a3261b] bg-[#fdecea] text-[#8a1f16]';
  return <p role="status" className={message ? `rounded-xl border px-3 py-2 text-sm ${tone}` : 'ui-sr-only'}>{message}</p>;
}

function Heading({title, description}: {title: string; description: string}) {
  return (
    <header className="grid gap-1 border-b border-[color:var(--line)] pb-4">
      <h2 className="ui-display text-lg font-bold">{title}</h2>
      <p className="ui-muted">{description}</p>
    </header>
  );
}

type FormProps = {title: string; description: string; action: (previous: AccountResult, form: FormData) => Promise<AccountResult>; submit: string; children: ReactNode};

function Form({title, description, action, submit, children}: FormProps) {
  const [result, send, pending] = useActionState(action, initial);
  // Submitting here, not through `action`, keeps the typed values when the server refuses them.
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => send(data));
  };
  return (
    <form action={send} onSubmit={onSubmit} aria-label={title} className={card}>
      <Heading title={title} description={description} />
      {children}
      <Notice ok={result.ok} message={result.message} />
      <button disabled={pending} className="ui-btn ui-btn-primary justify-self-end max-md:justify-self-stretch">{pending ? 'Saving…' : submit}</button>
    </form>
  );
}

function ProfileCard({account}: {account: AccountDetails}) {
  const router = useRouter();
  const [result, setResult] = useState<AccountResult>(initial);
  const [busy, setBusy] = useState(false);
  const current = account.picture_upload_id;
  const save = async (id: string | null) => {
    const saved = await setPicture(id);
    setResult(saved);
    if (saved.ok) router.refresh();
  };
  // Held while it runs, so a second click does not send it again.
  const remove = async () => {
    setBusy(true);
    await save(null);
    setBusy(false);
  };
  const choose = async (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    setBusy(true);
    setResult({ok: true, message: 'Uploading…'});
    const uploaded = await performUpload(file, {presign: presignUpload, complete: completeUpload});
    if (uploaded.ok) await save(uploaded.data.id);
    else setResult({ok: false, message: uploaded.error});
    input.value = ''; // so the same file can be chosen again
    setBusy(false);
  };
  return (
    <section aria-label="Profile picture" className={`${card} justify-items-center text-center lg:sticky lg:top-6`}>
      {current
        ? <img src={`/public/uploads/${current}`} alt="Your profile picture" width={112} height={112} className="h-28 w-28 rounded-full object-cover ring-4 ring-[color:var(--lime)]" />
        : <span aria-hidden="true" className="ui-display grid h-28 w-28 place-items-center rounded-full bg-[color:var(--lime)] text-3xl font-bold">{initials(account.name)}</span>}
      <div className="grid w-full gap-0.5">
        <p className="ui-display truncate text-lg font-bold">{account.name}</p>
        <p className="ui-muted break-all">{account.email}</p>
        <p className="mt-1 justify-self-center rounded-full bg-[color:var(--ink)] px-3 py-1 text-xs font-bold text-[color:var(--lime)]">Super admin</p>
      </div>
      <div className="grid w-full gap-2">
        <label className="ui-btn ui-btn-outline cursor-pointer justify-center focus-within:outline focus-within:outline-2">
          {busy ? 'Uploading…' : current ? 'Change picture' : 'Upload picture'}
          <input type="file" accept="image/jpeg,image/png" disabled={busy} onChange={choose} className="ui-sr-only" />
        </label>
        {current && <button type="button" disabled={busy} className="tap text-sm underline" onClick={remove}>Remove picture</button>}
        <p className="ui-muted text-xs">JPEG or PNG, up to 5 MB</p>
      </div>
      <Notice ok={result.ok} message={result.message} />
    </section>
  );
}

/** A requirement that is ticked once met. The words change too, so colour is not the only clue. */
function Rule({met, children}: {met: boolean; children: ReactNode}) {
  return <li className={met ? 'font-bold text-[#12583a]' : 'ui-muted'}><span aria-hidden="true">{met ? '✓ ' : '○ '}</span>{children}<span className="ui-sr-only">{met ? ' (done)' : ' (not yet)'}</span></li>;
}

function PasswordForm() {
  const [shown, setShown] = useState(false);
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const type = shown ? 'text' : 'password';
  return (
    <Form title="Change password" description="Your other devices are signed out when the password changes." action={changePassword} submit="Change password">
      <label className={labelled}>Current password<input name="current_password" type={type} required autoComplete="current-password" className={field} /></label>
      <div className="grid gap-4 md:grid-cols-2">
        <label className={labelled}>New password<input name="new_password" type={type} required minLength={12} maxLength={128} autoComplete="new-password" className={field} value={next} onChange={(e) => setNext(e.target.value)} /></label>
        <label className={labelled}>New password again<input name="confirm_password" data-match="new_password" type={type} required minLength={12} maxLength={128} autoComplete="new-password" className={field} value={again} onChange={(e) => setAgain(e.target.value)} /></label>
      </div>
      <ul aria-label="Password rules" className="grid gap-1 text-sm">
        <Rule met={next.length >= 12}>At least 12 characters</Rule>
        <Rule met={again.length > 0 && next === again}>Both new passwords match</Rule>
      </ul>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={shown} onChange={(e) => setShown(e.target.checked)} />Show passwords</label>
      <label className={labelled}>Authenticator code<input name="otp" required inputMode="numeric" pattern="[0-9]{6}" data-error="Enter the 6-digit code from your authenticator app." maxLength={6} autoComplete="one-time-code" placeholder="6 digits" className={`${field} max-w-48 tracking-[0.3em]`} /></label>
    </Form>
  );
}

export function AccountSettings({account}: {account: AccountDetails}) {
  return (
    <div className="grid max-w-5xl items-start gap-5 lg:grid-cols-[280px_1fr]">
      <ProfileCard account={account} />
      <div className="grid gap-5">
        <Form title="Edit profile" description="The name shown at the top of every screen." action={saveProfile} submit="Save profile">
          <div className="grid gap-4 md:grid-cols-2">
            <label className={labelled}>Name<input name="name" required maxLength={120} autoComplete="name" defaultValue={account.name} className={field} /></label>
            <label className={labelled}>Phone<input name="phone" type="tel" maxLength={20} autoComplete="tel" defaultValue={account.phone} className={field} /></label>
          </div>
          <label className={labelled}>Sign-in email<input value={account.email} readOnly className={`${field} opacity-70`} /></label>
        </Form>
        <PasswordForm />
      </div>
    </div>
  );
}
