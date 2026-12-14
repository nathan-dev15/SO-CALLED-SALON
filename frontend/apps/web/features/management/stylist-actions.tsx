'use client';
import {useState, useTransition} from 'react';
import {deactivateStylist, resendStylistInvitation} from './actions';

const secondary = 'min-h-11 rounded border px-3 py-2';

/** Deactivate and resend invitation for one stylist. Deactivating asks first. */
export function StylistActions({id, name, status}: {id: string; name: string; status: unknown}) {
  const [message, setMessage] = useState('');
  const [confirming, setConfirming] = useState(false);
  const [pending, start] = useTransition();
  const run = (action: (id: string) => Promise<string>) =>
    start(async () => {
      setMessage('');
      try {
        setMessage(await action(id));
      } catch {
        setMessage('Service unavailable.');
      }
      setConfirming(false);
    });
  if (status !== 'disabled' && status !== 'invited' && status !== 'active') return null;

  return (
    <div role="group" aria-label={`Actions for ${name}`} className="grid gap-2 text-sm">
      {status === 'disabled' ? (
        <p>Deactivated. To invite this person again, add them with the same email.</p>
      ) : confirming ? (
        <>
          <p>Deactivate {name}? This removes their stylist access to this salon and invalidates any pending invitation.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" autoFocus disabled={pending} className={secondary} onClick={() => setConfirming(false)}>Keep stylist</button>
            <button type="button" disabled={pending} className="min-h-11 rounded bg-[#20231f] px-3 py-2 font-bold text-white" onClick={() => run(deactivateStylist)}>
              {pending ? 'Deactivating…' : 'Yes, deactivate'}
            </button>
          </div>
        </>
      ) : (
        <div className="flex flex-wrap gap-2">
          {status === 'invited' && (
            <button type="button" disabled={pending} className={secondary} onClick={() => run(resendStylistInvitation)}>
              {pending ? 'Sending…' : 'Resend invitation'}
            </button>
          )}
          <button type="button" disabled={pending} className={secondary} onClick={() => { setMessage(''); setConfirming(true); }}>Deactivate</button>
        </div>
      )}
      <p role="status">{message}</p>
    </div>
  );
}
