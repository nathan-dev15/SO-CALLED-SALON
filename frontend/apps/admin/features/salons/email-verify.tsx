'use client';
import {useRef, useState, useTransition} from 'react';
import {sendOwnerCode, verifyOwnerCode} from './actions';

const input = 'w-full min-h-11 rounded-xl border border-[color:var(--line)] bg-[color:var(--white)] px-3 font-normal';

/** The owner's name and email, proven with a code they read out. `onVerified` gets the code's id, or '' when
    the address is opened for change again. */
export function EmailVerify({onVerified}: {onVerified: (codeId: string) => void}) {
  const name = useRef<HTMLInputElement>(null);
  const email = useRef<HTMLInputElement>(null);
  const [codeId, setCodeId] = useState('');
  const [code, setCode] = useState('');
  const [verified, setVerified] = useState(false);
  const [message, setMessage] = useState('');
  const [busy, start] = useTransition();

  const send = () => {
    if (!name.current?.value.trim()) return setMessage('Enter the owner name first.');
    if (!email.current?.value.trim() || !email.current.validity.valid) return setMessage('Enter a valid owner email first.');
    const [to, who] = [email.current.value, name.current.value];
    start(async () => {
      const sent = await sendOwnerCode(to, who);
      if (sent.ok && sent.id) {
        setCodeId(sent.id);
        setCode('');
      }
      setMessage(sent.message);
    });
  };
  const verify = () =>
    start(async () => {
      const checked = await verifyOwnerCode(codeId, code);
      if (checked.ok) {
        setVerified(true);
        onVerified(codeId);
      }
      setMessage(checked.message);
    });
  // A code belongs to the address it was sent to.
  const retyped = () => {
    if (!codeId) return;
    setCodeId('');
    setCode('');
    setMessage('');
  };
  const change = () => {
    setVerified(false);
    setCodeId('');
    setCode('');
    setMessage('');
    onVerified('');
  };

  return (
    <div className="grid gap-3">
      <label className="grid gap-1 text-sm font-bold">Owner name<input ref={name} name="owner_name" required maxLength={120} className={input} /></label>
      <label className="grid gap-1 text-sm font-bold">Owner email<input ref={email} name="owner_email" type="email" required maxLength={254} autoComplete="off" readOnly={verified || busy} onChange={retyped} className={`${input} read-only:bg-[color:var(--ivory)]`} /></label>
      {verified ? (
        <div className="flex flex-wrap items-center gap-3">
          <span className="ui-pill">Email verified</span>
          <button type="button" className="ui-btn ui-btn-outline" onClick={change}>Change email</button>
        </div>
      ) : (
        <>
          <button type="button" className="ui-btn ui-btn-outline justify-self-start" disabled={busy} onClick={send}>{codeId ? 'Send again' : 'Send code'}</button>
          {codeId && (
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1 text-sm font-bold">6-digit code
                <input value={code} onChange={(event) => setCode(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); verify(); } }} inputMode="numeric" autoComplete="off" maxLength={6} className={input} />
              </label>
              <button type="button" className="ui-btn ui-btn-primary" disabled={busy || code.length !== 6} onClick={verify}>Verify</button>
            </div>
          )}
        </>
      )}
      {message && <p role="status" className="text-sm">{message}</p>}
    </div>
  );
}
