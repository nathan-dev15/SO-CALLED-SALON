'use client';
import {useEffect, useRef, type ReactNode} from 'react';
import {CloseIcon} from './icons';
/**
 * A right-hand sheet on the native `<dialog>`: the browser traps focus inside it while it is modal and closes
 * it on Escape, so no focus-trap library is needed. Focus goes back to whatever opened it, which the browser
 * does not promise once the sheet is opened from an effect. Position and backdrop are in tokens.css, because
 * `style-src 'self'` allows no style attribute.
 */
/** `className="ui-modal"` shows the same dialog centred, as a pop-up. */
export function Drawer({open, title, onClose, children, className = 'ui-drawer'}: {open: boolean; title: string; onClose: () => void; children: ReactNode; className?: string}) {
  const sheet = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const node = sheet.current;
    if (!node) return;
    if (open && !node.open) {
      opener.current = document.activeElement as HTMLElement | null;
      node.showModal();
    }
    if (!open && node.open) node.close();
  }, [open]);
  // Escape, the close button and `close()` all end in the dialog's own close event, so focus is restored once.
  const closed = () => {
    const back = opener.current;
    opener.current = null;
    back?.focus?.();
    onClose();
  };
  return <dialog ref={sheet} aria-label={title} className={className} onClose={closed}>
    <div className="ui-drawer-head">
      <h2 className="ui-display text-lg font-bold">{title}</h2>
      <button type="button" onClick={() => sheet.current?.close()} aria-label={`Close ${title}`} className="ui-drawer-close"><CloseIcon /></button>
    </div>
    {open && <div className="ui-drawer-body">{children}</div>}
  </dialog>;
}
