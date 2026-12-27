'use client';
import {useActionState} from 'react';
import type {ActionResult} from '@salon/ui';
import {markRead} from './actions';

const initial: ActionResult = {ok: false, message: ''};

/** The button is disabled while it runs, so a second click sends nothing. */
export function MarkRead({id, className, disabled, label, name}: {id?: string; className?: string | undefined; disabled?: boolean; label: string; name?: string}) {
  const [result, submit, pending] = useActionState(markRead.bind(null, id), initial);
  return (
    <form action={() => submit()}>
      <button className={className} disabled={disabled || pending} aria-label={name}>{pending ? 'Saving…' : label}</button>
      {result.message && <p role="alert">{result.message}</p>}
    </form>
  );
}
