'use client';
import {useActionState, useEffect, useRef, useState, type ReactNode} from 'react';
/**
 * A destructive action that takes a second, explicit click. Extracted from `Approval` in
 * apps/admin/features/salons/salons.tsx without changing how it behaves: one component for both states, so the
 * server's reply stays on screen after the record changes; the question is asked in a form, so the state change
 * and the reply are applied together and the question stays put while the action runs; Cancel takes focus when
 * the question appears and gives it back to the button that asked it; the reply is announced by `role="status"`.
 */
export type ActionResult = {ok: boolean; message: string};
export type ConfirmMutation = (previous: ActionResult) => Promise<ActionResult>;
const initial: ActionResult = {ok: false, message: ''};

export function ConfirmAction({label, question, confirmLabel, action, formLabel, busyLabel = 'Working…', cancelLabel = 'Cancel', variant = 'danger'}: {
  label: string;
  question: ReactNode;
  confirmLabel: string;
  action: ConfirmMutation;
  /** Names the question for a screen reader, e.g. `Confirm withdrawal for Lotus Salon`. */
  formLabel: string;
  busyLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'primary';
}) {
  const [result, submit, pending] = useActionState(action, initial);
  const [confirming, setConfirming] = useState(false);
  const askButton = useRef<HTMLButtonElement>(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    if (!confirming && restoreFocus.current) {
      restoreFocus.current = false;
      askButton.current?.focus();
    }
  }, [confirming]);

  const cancel = () => {
    restoreFocus.current = true;
    setConfirming(false);
  };
  // Inside a form action this update is applied together with the reply, so the question stays while waiting.
  const confirm = () => {
    setConfirming(false);
    submit();
  };
  const ask = `ui-btn ${variant === 'danger' ? 'ui-btn-danger' : 'ui-btn-primary'}`;
  return (
    <div className="ui-confirm">
      {confirming ? (
        <form action={confirm} aria-label={formLabel} className="ui-confirm-question">
          <p>{question}</p>
          <div className="flex flex-wrap gap-2">
            <button disabled={pending} className={ask}>{pending ? busyLabel : confirmLabel}</button>
            <button type="button" autoFocus disabled={pending} onClick={cancel} className="ui-btn ui-btn-outline">{cancelLabel}</button>
          </div>
        </form>
      ) : (
        <button ref={askButton} type="button" disabled={pending} onClick={() => setConfirming(true)} className={ask}>{pending ? busyLabel : label}</button>
      )}
      <p role="status">{result.message}</p>
    </div>
  );
}
