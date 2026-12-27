'use client';
import {useActionState} from 'react';
import type {ActionResult} from '@salon/ui';
import {setWaiver} from './actions';

const initial: ActionResult = {ok: false, message: ''};

export function WaiverToggle({on}: {on: boolean}) {
  // The button asks for the other state by name, so a repeated request cannot flip it back.
  const [result, submit, pending] = useActionState(setWaiver.bind(null, !on), initial);
  return (
    <form action={submit}>
      <button disabled={pending} className="ui-btn ui-btn-outline">{pending ? 'Saving…' : on ? 'Turn waiver off' : 'Turn waiver on'}</button>
      <p role="status">{result.message}</p>
    </form>
  );
}
