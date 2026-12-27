'use client';

import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import styles from './popover.module.css';

type Props = {
  className: string;
  label: string; // read by screen readers
  trigger: ReactNode;
  width?: number; // default: same as the button, at least 250px
  height: number; // rough menu height, used to decide whether to open upwards
  align?: 'left' | 'right';
  children: (close: () => void) => ReactNode;
};

/** Uses the browser's own popover: outside click and Escape close it,
 *  and it is never cut off by the scrolling table. */
export function Popover({ className, label, trigger, width, height, align = 'left', children }: Props) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const close = () => panel.current?.hidePopover();

  function place() {
    if (!button.current || !panel.current) return;
    const box = button.current.getBoundingClientRect();
    const { clientWidth, clientHeight } = document.documentElement;
    const w = width ?? Math.max(250, box.width);
    const left = align === 'right' ? box.right - w : box.left;
    const up = box.bottom + height > clientHeight && box.top > clientHeight - box.bottom;
    Object.assign(panel.current.style, {
      width: `${w}px`,
      left: `${Math.max(8, Math.min(left, clientWidth - w - 8))}px`,
      top: up ? 'auto' : `${box.bottom + 6}px`,
      bottom: up ? `${clientHeight - box.top + 6}px` : 'auto',
      maxHeight: `${(up ? box.top : clientHeight - box.bottom) - 14}px`,
    });
  }

  // Close when the page scrolls, but not when the menu itself scrolls.
  useEffect(() => {
    if (!open) return;
    const onScroll = (event: Event) => {
      if (!panel.current?.contains(event.target as Node)) panel.current?.hidePopover();
    };
    const onResize = () => panel.current?.hidePopover();
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', onResize);
    };
  }, [open]);

  return (
    <>
      <button ref={button} type="button" className={className} aria-label={label} data-open={open} popoverTarget={id}>
        {trigger}
      </button>
      <div
        ref={panel}
        id={id}
        popover="auto"
        role="group"
        aria-label={label}
        className={styles.popover}
        onBeforeToggle={(event) => event.newState === 'open' && place()}
        onToggle={(event) => setOpen(event.newState === 'open')}
      >
        {open && children(close)}
      </div>
    </>
  );
}
