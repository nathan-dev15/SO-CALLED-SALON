'use client';
import {useEffect, useRef, useState} from 'react';
import {plural, sameMonth} from './dates';
import {Icon} from './icon';
import theme from './theme.module.css';
import type {CalendarState} from './useCalendar';
import styles from './branch-picker.module.css';

export function BranchPicker({calendar}: {calendar: CalendarState}) {
  const {board, branchIds, date, ready, pickBranches} = calendar;
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const all = board.branches.map((b) => b.id);
  const allOn = branchIds.length === all.length;
  const only = board.branches.find((b) => b.id === branchIds[0]);
  const label = allOn ? 'All branches' : branchIds.length === 1 && only ? `${only.name} branch` : `${branchIds.length} branches`;

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);

  const close = () => {
    setOpen(false);
    trigger.current?.focus();
  };

  return (
    <div ref={root} className={styles.root} onKeyDown={(event) => { if (event.key === 'Escape' && open) close(); }}>
      <button ref={trigger} type="button" className={styles.trigger} aria-expanded={open} aria-label={`Choose branches, ${label} selected`} onClick={() => setOpen(!open)}>
        <Icon name="store" />
        <span className="flex-1 text-left whitespace-nowrap">{label}</span>
        <Icon name="down" size={16} weight={2.2} />
      </button>
      {open && (
        <div role="group" aria-label="Branches" className={styles.menu}>
          <label className={styles.option}>
            <input type="checkbox" checked={allOn} disabled={all.length === 1} onChange={() => pickBranches(allOn ? all.slice(0, 1) : all)} />
            <strong>All branches</strong>
          </label>
          <hr className={styles.divider} />
          {board.branches.map((branch) => {
            const on = branchIds.includes(branch.id);
            const staff = board.stylists.filter((s) => s.branchIds.includes(branch.id));
            const count = board.bookings.filter((b) => b.branchId === branch.id && sameMonth(b.date, date)).length;
            return (
              <label key={branch.id} className={styles.option} data-on={on}>
                {/* One branch always stays selected, so the calendar is never empty by mistake. */}
                <input type="checkbox" checked={on} disabled={on && branchIds.length === 1} onChange={() => pickBranches(all.filter((id) => (id === branch.id ? !on : branchIds.includes(id))))} />
                <span className="min-w-0 flex-1 leading-[1.35]">
                  <strong className="block">{branch.name}</strong>
                  <span className={`block text-[13px] ${theme.muted}`}>{plural(staff.length, 'stylist')}{ready && ` · ${plural(count, 'booking')} this month`}</span>
                </span>
              </label>
            );
          })}
          <button type="button" className={styles.done} onClick={close}>Done</button>
        </div>
      )}
    </div>
  );
}
