'use client';
import {useEffect, useRef, useState} from 'react';
import {addDays, addMonths, daysBetween, monthStart, monthWeeks, weekStart, type DateKey} from '../calendar/dates';
import type {CalendarView} from '../calendar/useCalendar';
import {addLeave, checkChange, loadAvailability, previewSlots, removeLeave, saveHours} from './actions';
import type {Appointment, Data, Failure, Loaded, LoadResult, PreviewResult, Stylist} from './model';
import {applyRule, checkDay, checkLeave, checkWeek, dayRule, isoWeekday, sameHours, type DayRule, type LeaveBlock, type Range} from './schedule';

export type Tab = 'hours' | 'leave' | 'preview';
export type AvailabilityState = ReturnType<typeof useAvailability>;
export type Problem = {scope: 'hours' | 'leave'; message: string; signIn?: boolean; conflicts: Appointment[]};
type Move = {date?: DateKey; stylistId?: string};
type LeaveDraft = {from: DateKey; to: DateKey; reason: string};

/** A change of weekly hours or leave costs the server's write limit, so the preview waits for typing to stop. */
const PREVIEW_WAIT = 500;
const NO_DATA: Data = {today: '', nowMinute: 0, salonName: '', branches: [], services: [], salonHours: [], closures: [], stylists: [], bookings: []};
const NO_STYLIST: Stylist = {id: '', name: '', branchIds: [], ownHours: false, version: '', hours: [], leave: []};
const unreachable: Failure = {ok: false, message: 'We could not reach the server. What you typed is still here. Try again.'};
const HOURS_CLASH = 'These appointments would no longer fit. Reschedule or cancel them first.';
const LEAVE_CLASH = 'You can’t add this leave yet. Reschedule or cancel first:';
const STALE = 'These hours were changed somewhere else. The latest are loaded and your changes are still here. Check them and save again.';

export function useAvailability(initial: LoadResult, serverToday: DateKey, canWrite: boolean) {
  const [loaded, setLoaded] = useState<(Loaded & {stamp: number}) | null>(initial.ok ? {...initial, stamp: 0} : null);
  const [failure, setFailure] = useState<(Failure & {from: DateKey}) | null>(initial.ok ? null : {...initial, from: monthWeeks(serverToday).from});
  const data = loaded?.data ?? NO_DATA;
  const today = data.today || serverToday;

  const [pickedStylist, setStylistId] = useState('');
  const [pickedBranch, setBranchId] = useState('');
  // Tomorrow, or Monday when tomorrow is a Sunday.
  const [date, setDate] = useState(() => addDays(today, isoWeekday(today) === 6 ? 2 : 1));
  const [view, setView] = useState<CalendarView>('Week');
  const [tab, setTabState] = useState<Tab>('hours');
  const [draft, setDraft] = useState<DayRule | null>(null);
  const [pickedDays, setPickedDays] = useState<number[] | null>(null);
  const [leaveDraft, setLeaveDraft] = useState<LeaveDraft | null>(null);
  const [pickedService, setServiceId] = useState('');
  const [notice, setNotice] = useState('');
  const [problem, setProblem] = useState<Problem | null>(null);
  const [pending, setPending] = useState<Move | null>(null);
  /** Which save is running. The ref stops a second press in the same tick, before React has drawn again. */
  const [saving, setSaving] = useState<string | null>(null);
  const locks = useRef(new Set<string>());
  const [preview, setPreview] = useState<{key: string; result: PreviewResult} | null>(null);

  const stylist = data.stylists.find((s) => s.id === pickedStylist) ?? data.stylists[0] ?? NO_STYLIST;
  const branches = data.branches.filter((b) => data.stylists.some((s) => s.branchIds.includes(b.id)));
  const branchId = stylist.branchIds.includes(pickedBranch) ? pickedBranch : (stylist.branchIds[0] ?? '');
  const team = data.stylists.filter((s) => !branchId || s.branchIds.length === 0 || s.branchIds.includes(branchId));

  const needed = monthWeeks(date);
  const ready = loaded !== null && loaded.from <= needed.from && needed.to <= loaded.to;
  const failed = !ready && failure?.from === needed.from;

  const accept = (result: Loaded) => {
    setLoaded((before) => ({...result, stamp: (before?.stamp ?? 0) + 1}));
    setFailure(null);
  };

  useEffect(() => {
    if (ready || failed) return;
    let stale = false;
    const from = needed.from;
    const refused = (result: Failure) => setFailure({...result, from});
    loadAvailability(from).then(
      (result) => {
        if (stale) return;
        if (result.ok) accept(result);
        else refused(result);
      },
      () => {
        if (!stale) refused({ok: false, message: 'Availability could not be loaded.'});
      },
    );
    return () => {
      stale = true;
    };
  }, [ready, failed, needed.from]);

  // Working hours
  const saved = dayRule(stylist.hours, isoWeekday(date));
  const rule = draft ?? saved.rule;
  const days = pickedDays ?? [isoWeekday(date)];
  const proposed = draft || pickedDays ? applyRule(stylist.hours, rule, days) : stylist.hours;
  const dirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(saved.rule);
  const changed = !sameHours(proposed, stylist.hours);
  const invalid = draft || pickedDays ? (checkDay(rule) ?? (days.length === 0 ? 'Choose at least one weekday.' : checkWeek(proposed))) : null;
  const canSave = canWrite && ready && changed && !invalid;

  // Leave
  const from = date < today ? today : date;
  const leave = leaveDraft ?? {from, to: from, reason: ''};
  const leaveInvalid = checkLeave(leave.from, leave.to, today);

  // Preview: asked for once the choice has stopped changing, and an answer to an older choice is dropped.
  const serviceId = data.services.some((s) => s.id === pickedService) ? pickedService : (data.services[0]?.id ?? '');
  const unsaved = (dirty || changed) && !invalid;
  const broken = dirty && invalid !== null;
  const previewKey = ready && stylist.id && serviceId && !broken
    ? JSON.stringify([stylist.id, date, serviceId, unsaved ? proposed : null, loaded.stamp])
    : '';
  useEffect(() => {
    if (!previewKey) return;
    let stale = false;
    const timer = setTimeout(() => {
      const [id, day, service, hours] = JSON.parse(previewKey) as [string, string, string, Range[] | null];
      previewSlots(id, day, service, hours ?? undefined).then(
        (result) => {
          if (!stale) setPreview({key: previewKey, result});
        },
        () => {
          if (!stale) setPreview({key: previewKey, result: unreachable});
        },
      );
    }, PREVIEW_WAIT);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [previewKey]);

  const clearMessages = () => {
    setProblem(null);
    setNotice('');
  };
  // Moving to another date or stylist never drops unsaved work silently.
  const apply = (move: Move) => {
    if (move.date) setDate(move.date);
    if (move.stylistId) setStylistId(move.stylistId);
    setDraft(null);
    setPickedDays(null);
    setLeaveDraft(null);
    setPending(null);
    clearMessages();
  };
  const move = (next: Move) => {
    if (saving || ((next.date ?? date) === date && (next.stylistId ?? stylist.id) === stylist.id)) return;
    if (dirty) setPending(next);
    else apply(next);
  };

  /** One save at a time for a stylist. Answers `true` when it was saved. */
  const run = async (key: string, scope: Problem['scope'], work: (id: string, fail: (result: Failure | Appointment[], message?: string) => false) => Promise<boolean>) => {
    const id = stylist.id;
    if (!canWrite || locks.current.has(id)) return false;
    locks.current.add(id);
    setSaving(key);
    clearMessages();
    const fail = (result: Failure | Appointment[], message = '') => {
      setProblem(Array.isArray(result) ? {scope, message, conflicts: result} : {scope, message: result.message, signIn: result.signIn, conflicts: []});
      return false as const;
    };
    try {
      return await work(id, fail);
    } catch {
      return fail(unreachable);
    } finally {
      locks.current.delete(id);
      setSaving(null);
    }
  };

  const reload = async () => {
    const result = await loadAvailability(needed.from);
    if (result.ok) accept(result);
  };

  /** Checks for appointments first, then saves. `null` puts the stylist back on the salon's hours. */
  const putHours = (key: 'hours' | 'salon', hours: Range[] | null) =>
    run(key, 'hours', async (id, fail) => {
      const checked = await checkChange(id, {hours});
      if (!checked.ok) return fail(checked);
      if (checked.conflicts.length) return fail(checked.conflicts, HOURS_CLASH);
      const result = await saveHours(id, stylist.version, hours);
      if (result.ok) {
        const patch = {hours: hours ?? data.salonHours, ownHours: hours !== null, version: result.version};
        setLoaded((before) => before && {...before, stamp: before.stamp + 1, data: {...before.data, stylists: before.data.stylists.map((s) => (s.id === id ? {...s, ...patch} : s))}});
        setDraft(null);
        setPickedDays(null);
        setPending(null);
        await reload();
        setNotice(result.changed ? 'Availability saved.' : 'These hours were already saved.');
        return true;
      }
      if (result.status !== 409) return fail(result);
      // Either someone else saved first, or an appointment arrived. What was typed stays on screen.
      if (hours) setDraft(rule);
      await reload();
      const again = await checkChange(id, {hours});
      return again.ok && again.conflicts.length ? fail(again.conflicts, HOURS_CLASH) : fail({ok: false, message: STALE});
    });

  const submitLeave = () => {
    if (leaveInvalid || !ready) return;
    const change = {from: leave.from, to: leave.to};
    void run('leave', 'leave', async (id, fail) => {
      const checked = await checkChange(id, {leave: change});
      if (!checked.ok) return fail(checked);
      if (checked.conflicts.length) return fail(checked.conflicts, LEAVE_CLASH);
      const result = await addLeave(id, change.from, change.to, leave.reason);
      if (!result.ok) {
        if (result.status !== 409) return fail(result);
        await reload();
        const again = await checkChange(id, {leave: change});
        return again.ok && again.conflicts.length ? fail(again.conflicts, LEAVE_CLASH) : fail(result);
      }
      setLeaveDraft(null);
      await reload();
      setNotice(result.count ? 'Leave added. Customers can no longer book those days.' : 'Those days were already on leave.');
      return true;
    });
  };

  const dropLeave = (block: LeaveBlock) =>
    void run(`remove:${block.from}`, 'leave', async (id, fail) => {
      const result = await removeLeave(id, block.from, block.to);
      if (!result.ok) return fail(result);
      await reload();
      setNotice(result.count ? 'Leave removed.' : 'That leave was already removed.');
      return true;
    });

  const week = daysBetween(weekStart(date), addDays(weekStart(date), 6));
  const month = daysBetween(monthStart(date), addDays(addMonths(date, 1), -1));
  const bookings = data.bookings.filter((b) => b.stylistId === stylist.id);

  return {
    data, hasData: loaded !== null, today, canWrite, ready, failure: failed ? failure : null,
    stylist, branches, branchId, team, date, view, tab, week, month,
    rule, saved: saved.rule, extraBreaks: saved.extra, days, dirty, changed, invalid, canSave,
    leave, leaveInvalid, saving, notice, problem, pending,
    serviceId, broken, unsaved,
    preview: preview && preview.key === previewKey ? preview.result : null,
    dayBookings: bookings.filter((b) => b.date === date).sort((a, b) => a.start - b.start),
    bookingsOn: (day: DateKey) => bookings.filter((b) => b.date === day).length,
    move, setView, setServiceId,
    shift: (step: 1 | -1) => move({date: view === 'Month' ? addMonths(date, step) : addDays(date, view === 'Week' ? 7 * step : step)}),
    setTab: (next: Tab) => {
      setTabState(next);
      setNotice('');
    },
    retry: () => setFailure(null),
    stay: () => setPending(null),
    leavePage: () => pending && apply(pending),
    pickBranch: (next: string) => {
      const first = data.stylists.find((s) => s.branchIds.includes(next));
      if (!first) return;
      setBranchId(next);
      if (!stylist.branchIds.includes(next)) move({stylistId: first.id});
    },
    editRule: (change: Partial<DayRule>) => {
      setDraft({...rule, ...change});
      clearMessages();
    },
    toggleDay: (day: number) => {
      setPickedDays(days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort());
      clearMessages();
    },
    discard: () => {
      setDraft(null);
      setPickedDays(null);
      clearMessages();
    },
    save: async () => (canSave ? putHours('hours', proposed) : false),
    resetToSalonHours: () => void (ready && !dirty && putHours('salon', null)),
    editLeave: (change: Partial<LeaveDraft>) => {
      setLeaveDraft({...leave, ...change});
      clearMessages();
    },
    submitLeave, dropLeave,
    dismiss: () => setNotice(''),
  };
}
