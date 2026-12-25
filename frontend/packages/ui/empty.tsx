import type {ReactNode} from 'react';
/** The prototype's `.empty`. The title is a paragraph, not a heading: a page keeps exactly one `<h1>`, and an
    empty list is not a new section of the document. `action` is the way out — a link or a button. */
export function EmptyState({title, body, action}: {title: string; body?: ReactNode; action?: ReactNode}) {
  return <div className="ui-empty grid justify-items-center gap-2">
    <p className="ui-display text-base font-bold text-[color:var(--ink)]">{title}</p>
    {body && <p className="max-w-prose">{body}</p>}
    {action}
  </div>;
}
