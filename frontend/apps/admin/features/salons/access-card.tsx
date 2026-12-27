'use client';
import {useEffect, useRef, useState} from 'react';

export type Access = {loginUrl: string; email: string; password: string | null};

/** How the owner signs in. The password is held only here, on screen, and cannot be fetched again. */
export function AccessCard({access}: {access: Access}) {
  const rows = [['Login URL', access.loginUrl], ['Email', access.email], ...(access.password ? [['Temporary password', access.password]] : [])] as [string, string][];
  // Focus brings the card into view: it appears away from the button that made it.
  const card = useRef<HTMLElement>(null);
  useEffect(() => card.current?.focus(), [access]);
  return (
    <section ref={card} tabIndex={-1} aria-label="Owner sign-in details" className="ui-card grid gap-3">
      <h2 className="ui-display text-xl font-bold">Owner sign-in details</h2>
      <dl className="grid gap-3">
        {rows.map(([label, text]) => <CopyRow key={label} label={label} text={text} />)}
      </dl>
      <p className="ui-muted">
        {access.password
          ? 'Give these to the owner now: the password is shown only once, works for 72 hours and must be changed at first sign-in.'
          : 'This owner already has a password and keeps it.'}
      </p>
    </section>
  );
}

function CopyRow({label, text}: {label: string; text: string}) {
  const [copied, setCopied] = useState('');
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied('Copied');
    } catch {
      setCopied('Select and copy it');
    }
  };
  return (
    <div className="grid gap-1">
      <dt className="ui-muted">{label}</dt>
      <dd className="flex flex-wrap items-center gap-2">
        <code className="min-w-0 break-all font-bold">{text}</code>
        <button type="button" className="ui-btn ui-btn-outline" aria-label={`Copy ${label}`} onClick={copy}>Copy</button>
        <span role="status" className="ui-muted">{copied}</span>
      </dd>
    </div>
  );
}
