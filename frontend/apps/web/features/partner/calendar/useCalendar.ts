'use client';
import {useEffect, useRef, useState} from 'react';
import {loadBoard} from './actions';
import {addDays, addMonths, daysBetween, monthStart, monthWeeks, sameMonth, weekStart, type DateKey} from './dates';
import type {Board, BoardResult, Booking, Failure, Loaded, Stylist} from './model';
import theme from './theme.module.css';

export type CalendarView = 'Month' | 'Week' | 'Day';
export type CalendarState = ReturnType<typeof useCalendar>;

const TONES = [theme.tone0, theme.tone1, theme.tone2, theme.tone3, theme.tone4, theme.tone5, theme.tone6];
const NO_BOARD: Board = {salonName: '', branches: [], stylists: [], bookings: [], leave: [], closures: [], hours: [], later: []};
/** Coming back to the page reads the dates again, but not more often than this. */
const FRESH_FOR = 30_000;
const lost: Failure = {message: 'The calendar could not be loaded.'};

/** Stylist ids in the order first seen, so a colour does not move when other dates are loaded. */
const withNew = (order: string[], board: Board) => [...order, ...board.stylists.map((s) => s.id).filter((id) => !order.includes(id))];

export function useCalendar(initial: BoardResult, serverToday: DateKey) {
  const [loaded, setLoaded] = useState<Loaded | null>(initial.ok ? initial : null);
  const [failure, setFailure] = useState<(Failure & {from: DateKey}) | null>(initial.ok ? null : {...initial, from: monthWeeks(serverToday).from});
  const [order, setOrder] = useState<string[]>(() => (initial.ok ? withNew([], initial.board) : []));
  const today = loaded?.today ?? serverToday;
  const [view, setView] = useState<CalendarView>('Month');
  const [date, setDate] = useState(serverToday);
  const [pickedStylist, setStylistId] = useState<string | null>(null);
  const [pickedBranches, setBranchIds] = useState<string[]>([]);
  const [openRef, setOpenRef] = useState<string | null>(null);

  const board = loaded?.board ?? NO_BOARD;
  const needed = monthWeeks(date);
  const ready = loaded !== null && loaded.from <= needed.from && needed.to <= loaded.to;
  const failed = !ready && failure?.from === needed.from;

  useEffect(() => {
    if (ready || failed) return;
    let stale = false;
    const from = needed.from;
    loadBoard(from).then(
      (result) => {
        if (stale) return;
        if (!result.ok) return setFailure({...result, from});
        setLoaded(result);
        setOrder((known) => withNew(known, result.board));
        setFailure(null);
      },
      () => {
        if (!stale) setFailure({...lost, from});
      },
    );
    return () => {
      stale = true;
    };
  }, [ready, failed, needed.from]);

  // New bookings show when the owner comes back to the page. A failure here leaves the screen as it is.
  const readAt = useRef(0);
  const shownFrom = loaded?.from;
  useEffect(() => {
    readAt.current = Date.now();
  }, [shownFrom]);
  useEffect(() => {
    if (!ready || !shownFrom) return;
    let stale = false;
    const again = () => {
      if (document.visibilityState !== 'visible' || Date.now() - readAt.current < FRESH_FOR) return;
      readAt.current = Date.now();
      loadBoard(shownFrom).then(
        (result) => {
          if (stale || !result.ok) return;
          setLoaded(result);
          setOrder((known) => withNew(known, result.board));
        },
        () => {},
      );
    };
    document.addEventListener('visibilitychange', again);
    window.addEventListener('focus', again);
    return () => {
      stale = true;
      document.removeEventListener('visibilitychange', again);
      window.removeEventListener('focus', again);
    };
  }, [ready, shownFrom]);

  const all = board.branches.map((b) => b.id);
  const kept = all.filter((id) => pickedBranches.includes(id));
  const branchIds = kept.length ? kept : all.slice(0, 1);
  const allBranches = branchIds.length === all.length;

  /** Bookings of the chosen branches. One at a branch no longer listed is kept only while every branch is chosen. */
  const inChosen = (branchId: string) => branchIds.includes(branchId) || (allBranches && !all.includes(branchId));
  const inBranches = ready ? board.bookings.filter((b) => inChosen(b.branchId)) : [];
  /** Stylists who work in, or have a booking at, the chosen branches. */
  const team = board.stylists.filter((s) => s.branchIds.some((id) => branchIds.includes(id)) || inBranches.some((b) => b.stylistId === s.id));
  const stylistId = team.some((s) => s.id === pickedStylist) ? pickedStylist : null;
  const shown = stylistId ? team.filter((s) => s.id === stylistId) : team;

  const byDate = new Map<DateKey, Booking[]>();
  const sorted = inBranches.filter((b) => !stylistId || b.stylistId === stylistId).sort((a, b) => a.date.localeCompare(b.date) || a.start - b.start);
  for (const booking of sorted) byDate.set(booking.date, [...(byDate.get(booking.date) ?? []), booking]);

  const stylists = new Map<string, Stylist>(board.stylists.map((s) => [s.id, s]));
  const range = view === 'Day' ? [date]
    : view === 'Week' ? daysBetween(weekStart(date), addDays(weekStart(date), 6))
    : daysBetween(monthStart(date), addDays(addMonths(date, 1), -1));

  const bookingsOn = (day: DateKey) => byDate.get(day) ?? [];
  const awayOn = (day: DateKey) => (ready ? shown.filter((s) => board.leave.some((l) => l.stylistId === s.id && l.date === day)) : []);
  const closureOn = (day: DateKey) => (ready ? board.closures.find((c) => c.date === day) : undefined);

  const laterDay = ready
    ? board.later.filter((l) => l.date > date && inChosen(l.branchId) && (!stylistId || l.stylistId === stylistId)).map((l) => l.date).sort()[0] ?? null
    : null;

  const select = (day: DateKey, ref: string | null = null) => {
    setDate(day);
    setOpenRef(ref);
  };
  const shift = (step: 1 | -1) => {
    if (view === 'Day') return select(addDays(date, step));
    if (view === 'Week') return select(addDays(date, 7 * step));
    const first = addMonths(date, step);
    select(sameMonth(first, today) ? today : first);
  };

  return {
    board, hasBoard: loaded !== null, today, view, date, stylistId, branchIds, openRef, team, shown, stylists, range, ready,
    failure: failed ? failure : null,
    tone: (id: string) => TONES[Math.max(0, order.indexOf(id)) % TONES.length]!,
    bookingsOn,
    awayOn,
    closureOn,
    /** True when nobody in the current filter is working. */
    isLeave: (day: DateKey) => shown.length > 0 && awayOn(day).length === shown.length,
    nextBusyDay: [...byDate.keys()].find((day) => day > date) ?? null,
    laterDay,
    retry: () => setFailure(null),
    setView, setOpenRef, select, shift,
    pickStylist: (id: string | null) => {
      setStylistId(id);
      setOpenRef(null);
    },
    pickBranches: (ids: string[]) => {
      setBranchIds(ids);
      setStylistId(null);
      setOpenRef(null);
    },
  };
}
