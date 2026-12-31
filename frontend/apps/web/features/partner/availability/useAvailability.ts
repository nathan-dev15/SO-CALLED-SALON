'use client';
import {useEffect, useRef, useState} from 'react';
import {addDays, addMonths, daysBetween, monthStart, monthWeeks, plural, weekStart, type DateKey} from '../calendar/dates';
import type {CalendarView} from '../calendar/useCalendar';
import {addBlock, addLeave, addLeaveDates, checkChange, loadAvailability, previewSlots, removeBlock, removeLeave, saveDateHours, saveHours, saveRules, saveSettings} from './actions';
import type {Appointment, Data, Failure, Loaded, LoadResult, PreviewResult, Proposal, Rules, Stylist} from './model';
import {
  applyRule, checkBlock, checkDay, checkLeave, checkReason, checkWeek, contiguous, dayRule, groupBlocks, isoWeekday, MAX_LEAVE_AHEAD,
  rangesFromRule, sameHours, scopeDates, toMinutes, WEEKDAYS, type BlockDraft, type BlockGroup, type DayRule, type LeaveBlock, type Range, type Scope, type Span,
} from './schedule';

export type Tab = 'hours' | 'leave' | 'rules' | 'preview';
export type AvailabilityState = ReturnType<typeof useAvailability>;
export type Problem = {scope: 'hours' | 'leave' | 'rules' | 'settings' | 'window'; message: string; signIn?: boolean; conflicts: Appointment[]};
type Move = {date?: DateKey; stylistId?: string};
type Fail = (result: Failure | Appointment[], message?: string) => false;
/** Puts back what the last save replaced, by saving again. */
type Undo = {scope: Problem['scope']; send: () => Promise<{ok: true} | Failure>};
type Notice = {text: string; undo?: Undo};
type RulesDraft = Omit<Rules, 'interval'>;

/** A change of weekly hours or leave costs the server's write limit, so the preview waits for typing to stop. */
const PREVIEW_WAIT = 500;
const NO_DATA: Data = {today: '', nowMinute: 0, salonName: '', branches: [], services: [], salonHours: [], stylistsCanEdit: false, advanceBooking: {weeks: null, openUntil: '', nextOpening: null, choices: []}, closures: [], stylists: [], bookings: []};
const NO_STYLIST: Stylist = {
  id: '', name: '', branchIds: [], ownHours: false, version: '', hours: [], leave: [], dateHours: [], blocks: [],
  rules: {interval: 15, notice: 60, accepts: true, excluded: [], version: ''},
};
const unreachable: Failure = {ok: false, message: 'We could not reach the server. What you typed is still here. Try again.'};
const HOURS_CLASH = 'These appointments would no longer fit. Reschedule or cancel them first.';
const LEAVE_CLASH = 'You can’t add this leave yet. Reschedule or cancel first:';
const BLOCK_CLASH = 'You can’t block this time yet. Reschedule or cancel first:';
const STALE = 'This was changed somewhere else. The latest is loaded and your changes are still here. Check them and save again.';
const CONFLICTS: Record<string, string> = {
  booking_conflict: 'An appointment no longer fits. Nothing was saved. Reschedule or cancel it first.',
  block_overlap: 'This overlaps a block already saved. Nothing was saved.',
};
const conflictText = (result: Failure) => CONFLICTS[result.code ?? ''] ?? STALE;
/** No definite answer: the change may or may not have been made. */
const lostAnswer = (failure: Failure) => !failure.signIn && (failure.status === undefined || failure.status === 0 || failure.status >= 500);
/** The day the screen opens on: tomorrow, or Monday when today is a Saturday. */
const openingDate = (today: DateKey) => addDays(today, isoWeekday(today) === 6 ? 2 : 1);
const periodsOn = (stylist: Stylist, date: DateKey): Span[] =>
  stylist.dateHours.filter((h) => h.date === date).map(({start, end}) => ({start, end})).sort((a, b) => a.start - b.start);
const sorted = (ids: string[]) => [...ids].sort().join();
const sameRules = (a: RulesDraft, b: RulesDraft) => a.notice === b.notice && a.accepts === b.accepts && sorted(a.excluded) === sorted(b.excluded);

export function useAvailability(initial: LoadResult, serverToday: DateKey, canWrite: boolean) {
  const [loaded, setLoaded] = useState<(Loaded & {stamp: number}) | null>(initial.ok ? {...initial, stamp: 0} : null);
  const data = loaded?.data ?? NO_DATA;
  const today = data.today || serverToday;
  const [date, setDate] = useState(() => openingDate(today));
  // A failed first load belongs to the month the screen opens on, which is not always this month.
  const [failure, setFailure] = useState<(Failure & {from: DateKey}) | null>(initial.ok ? null : {...initial, from: monthWeeks(openingDate(serverToday)).from});

  const [pickedStylist, setStylistId] = useState('');
  const [pickedBranch, setBranchId] = useState('');
  const [view, setView] = useState<CalendarView>('Week');
  const [tab, setTabState] = useState<Tab>('hours');
  const [draft, setDraft] = useState<DayRule | null>(null);
  const [intervalDraft, setIntervalDraft] = useState<number | null>(null);
  const [rulesDraft, setRulesDraft] = useState<RulesDraft | null>(null);
  const [blockDraft, setBlockDraft] = useState<BlockDraft | null>(null);
  const [scope, setScope] = useState<Scope>('date');
  const [scopeDays, setScopeDays] = useState([1, 2, 3, 4, 5, 6]);
  const [pickedService, setServiceId] = useState('');
  const [notice, setNotice] = useState<Notice | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [pending, setPending] = useState<Move | null>(null);
  /** Which save is running. The ref stops a second press in the same tick, before React has drawn again. */
  const [saving, setSaving] = useState<string | null>(null);
  /** Which setting of the whole salon is being saved. */
  const [salonSaving, setSalonSaving] = useState<'switch' | 'window' | null>(null);
  const [windowDraft, setWindowDraft] = useState<{weeks: number | null} | null>(null);
  /** A save got no answer and the data could not be read again: nothing may be saved until it has been. */
  const [unsure, setUnsure] = useState(false);
  const locks = useRef(new Set<string>());
  const reads = useRef(0);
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
    setUnsure(false);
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

  /** Reads the data again. An answer that a later read has overtaken is dropped. */
  const reload = async () => {
    const mine = ++reads.current;
    try {
      const result = await loadAvailability(needed.from);
      if (mine !== reads.current) return true;
      if (result.ok) accept(result);
      return result.ok;
    } catch {
      return false;
    }
  };

  // Working hours
  const weekdayNow = isoWeekday(date);
  const ownPeriods = periodsOn(stylist, date);
  const hasOwnHours = ownPeriods.length > 0;
  const saved = dayRule(hasOwnHours ? ownPeriods.map((p) => ({weekday: weekdayNow, ...p})) : stylist.hours, weekdayNow);
  const rule = draft ?? saved.rule;
  const dirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(saved.rule);
  const weekly = scope === 'weekly';
  const targets = scopeDates(scope, date, scopeDays, today);
  const proposedWeek = weekly ? applyRule(stylist.hours, rule, scopeDays) : stylist.hours;
  const weeklyChanged = weekly && !sameHours(proposedWeek, stylist.hours);
  const interval = intervalDraft ?? stylist.rules.interval;
  const intervalDirty = interval !== stylist.rules.interval;
  // Copying hours that were not edited never closes anything, and does not come along with a new interval.
  const hoursWanted = dirty || (!intervalDirty && rule.enabled && (weekly ? weeklyChanged : scope !== 'date'));
  const closing = !weekly && !rule.enabled;
  const noDates = () => {
    if (date < today) return 'These dates have passed. Choose today or a later date.';
    if (date > addDays(today, MAX_LEAVE_AHEAD)) return `Dates more than ${MAX_LEAVE_AHEAD} days ahead cannot be changed.`;
    return 'None of these dates can be changed. Choose other weekdays.';
  };
  const invalid = !hoursWanted ? null
    // Leave takes no interval, and one press must be one request.
    : closing && intervalDirty ? 'Save the new slot interval before closing days: discard one of the two changes.'
    : checkDay(rule) ?? (scope !== 'date' && scopeDays.length === 0 ? 'Choose at least one weekday.' : weekly ? checkWeek(proposedWeek) : targets.length === 0 ? noDates() : null);
  const locked = saving !== null || unsure;
  const canSave = canWrite && ready && !unsure && !invalid && (hoursWanted || intervalDirty);
  const summary = !hoursWanted
    ? (intervalDirty ? 'Changes the slot interval, on every day.' : 'No changes yet.')
    : closing ? `Adds full-day leave on ${plural(targets.length, 'date')}.`
    : weekly ? `Changes every ${scopeDays.length === 7 ? 'day' : scopeDays.map((d) => WEEKDAYS[d - 1]).join(', ')}.`
    : `Changes ${plural(targets.length, 'date')}.`;

  // Booking rules
  const savedRules: RulesDraft = {notice: stylist.rules.notice, accepts: stylist.rules.accepts, excluded: stylist.rules.excluded};
  const rules = rulesDraft ?? savedRules;
  const rulesDirty = rulesDraft !== null && !sameRules(rulesDraft, savedRules);
  const rulesInvalid = rules.accepts && data.services.length > 0 && data.services.every((service) => rules.excluded.includes(service.id))
    ? 'Choose at least one service, or switch off scheduled appointments.'
    : null;
  const canSaveRules = canWrite && ready && !unsure && rulesDirty && !rulesInvalid;

  // How far ahead customers can book, for the whole salon.
  const chosenWeeks = windowDraft ? windowDraft.weeks : data.advanceBooking.weeks;
  const windowDirty = chosenWeeks !== data.advanceBooking.weeks;
  const chosenWindow = data.advanceBooking.choices.find((c) => c.weeks === chosenWeeks);

  // Leave and blocks
  const from = date < today ? today : date;
  const block: BlockDraft = blockDraft ?? {allDay: true, from, to: from, start: '15:00', end: '16:00', reason: ''};
  const blockInvalid = block.allDay ? (checkLeave(block.from, block.to, today) ?? checkReason(block.reason)) : checkBlock(block, today, data.nowMinute);

  // Preview: asked for once the choice has stopped changing, and an answer to an older choice is dropped.
  const serviceId = data.services.some((s) => s.id === pickedService) ? pickedService : (data.services[0]?.id ?? '');
  const appliesHere = weekly ? (dirty || weeklyChanged) && !hasOwnHours && scopeDays.includes(weekdayNow) : dirty && targets.includes(date);
  const unsaved = appliesHere && !invalid;
  const broken = dirty && checkDay(rule) !== null;
  /** The unsaved edit closes this date: there is nothing to ask the server. */
  const closedByDraft = unsaved && !rule.enabled;
  const override: Range[] | null = unsaved && rule.enabled ? rangesFromRule(rule).map((span) => ({weekday: weekdayNow, ...span})) : null;
  const previewKey = ready && stylist.id && serviceId && !broken && !closedByDraft
    ? JSON.stringify([stylist.id, date, serviceId, override, loaded.stamp])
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
    setNotice(null);
  };
  const say = (text: string, undo?: Undo) => setNotice({text, undo});
  const patch = (id: string, change: (s: Stylist) => Partial<Stylist>) =>
    setLoaded((before) => before && {...before, stamp: before.stamp + 1, data: {...before.data, stylists: before.data.stylists.map((s) => (s.id === id ? {...s, ...change(s)} : s))}});

  // Moving to another date or stylist never drops unsaved work silently.
  const apply = (move: Move) => {
    if (move.date) setDate(move.date);
    if (move.stylistId) {
      setStylistId(move.stylistId);
      setRulesDraft(null);
      setIntervalDraft(null);
    }
    setDraft(null);
    setBlockDraft(null);
    setPending(null);
    clearMessages();
  };
  const move = (next: Move) => {
    const otherStylist = (next.stylistId ?? stylist.id) !== stylist.id;
    if (saving || ((next.date ?? date) === date && !otherStylist)) return;
    if (dirty || (otherStylist && (rulesDirty || intervalDirty))) setPending(next);
    else apply(next);
  };

  /** The one place a save starts: one at a time for each `key`. Answers `true` when it was saved. */
  const exclusive = async (key: string, scopeOfProblem: Problem['scope'], busy: (on: boolean) => void, work: (fail: Fail) => Promise<boolean>) => {
    if (!canWrite || unsure || locks.current.has(key)) return false;
    locks.current.add(key);
    busy(true);
    clearMessages();
    let lost = false;
    const fail: Fail = (result, message = '') => {
      if (!Array.isArray(result) && lostAnswer(result)) lost = true;
      setProblem(Array.isArray(result) ? {scope: scopeOfProblem, message, conflicts: result} : {scope: scopeOfProblem, message: result.message, signIn: result.signIn, conflicts: []});
      return false;
    };
    try {
      return await work(fail);
    } catch {
      return fail(unreachable);
    } finally {
      // Read what is stored before another save is offered.
      if (lost && !(await reload())) setUnsure(true);
      locks.current.delete(key);
      busy(false);
    }
  };
  /** One save at a time for a stylist. */
  const run = (key: string, scopeOfProblem: Problem['scope'], work: (id: string, fail: Fail) => Promise<boolean>) => {
    const id = stylist.id;
    return exclusive(id, scopeOfProblem, (on) => setSaving(on ? key : null), (fail) => work(id, fail));
  };

  /** Checks for appointments first, then saves. Answers the server's reply, or `false` with the reason shown. */
  const guarded = async <T extends {ok: true}>(id: string, fail: Fail, proposal: Proposal, clash: string, send: () => Promise<T | Failure>): Promise<T | false> => {
    const checked = await checkChange(id, proposal);
    if (!checked.ok) return fail(checked);
    if (checked.conflicts.length) return fail(checked.conflicts, clash);
    const result = await send();
    if (result.ok) return result;
    if (result.status !== 409) return fail(result);
    // Either someone else saved first, or an appointment arrived. What was typed stays on screen.
    await reload();
    if (result.code !== 'stale_version') {
      const again = await checkChange(id, proposal);
      if (again.ok && again.conflicts.length) return fail(again.conflicts, clash);
    }
    return fail({...result, message: conflictText(result)});
  };
  /** A save that needs no appointment check. */
  const direct = async <T extends {ok: true}>(fail: Fail, send: () => Promise<T | Failure>): Promise<T | false> => {
    const result = await send();
    if (result.ok) return result;
    if (result.status !== 409) return fail(result);
    await reload();
    return fail({...result, message: conflictText(result)});
  };

  /** Keeps what is on screen, whatever the answer: a reload must not replace it. */
  const pinHours = () => setDraft(rule);

  const saveWeekly = async (id: string, fail: Fail, week: Range[] | null, slots?: number) => {
    const before = stylist.ownHours ? stylist.hours : null;
    const previousSlots = slots === undefined ? undefined : stylist.rules.interval;
    const result = await guarded(id, fail, {hours: week}, HOURS_CLASH, () => saveHours(id, stylist.version, week, slots));
    if (!result) return false;
    patch(id, (s) => ({
      hours: week ?? data.salonHours, ownHours: week !== null, version: result.version,
      rules: {...s.rules, interval: slots ?? s.rules.interval, version: result.rulesVersion},
    }));
    return {
      text: result.changed ? 'Availability saved.' : 'These hours were already saved.',
      undo: result.changed ? {scope: 'hours' as const, send: () => saveHours(id, result.version, before, previousSlots)} : undefined,
    };
  };

  const saveDates = async (id: string, fail: Fail, dates: DateKey[], periods: Span[] | null, slots?: number) => {
    const before = dates.map((day) => periodsOn(stylist, day));
    const previousSlots = slots === undefined ? undefined : stylist.rules.interval;
    const result = await guarded(id, fail, {dateHours: {dates, hours: periods}}, HOURS_CLASH, () => saveDateHours(id, stylist.version, dates, periods, slots));
    if (!result) return false;
    patch(id, (s) => ({
      version: result.version,
      rules: {...s.rules, interval: slots ?? s.rules.interval, version: result.rulesVersion},
      dateHours: [...s.dateHours.filter((h) => !dates.includes(h.date)), ...dates.flatMap((day) => (periods ?? []).map((p) => ({date: day, ...p})))],
    }));
    // One request can only put back one set of hours, so dates that differed cannot be undone.
    const same = before.every((p) => JSON.stringify(p) === JSON.stringify(before[0]));
    const previous = before[0]?.length ? before[0] : null;
    return {
      text: result.changed ? 'Availability saved.' : 'These hours were already saved.',
      undo: result.changed && same ? {scope: 'hours' as const, send: () => saveDateHours(id, result.version, dates, previous, previousSlots)} : undefined,
    };
  };

  /** A closed date, week or month is full-day leave on those dates, all saved or none. */
  const closeDates = async (id: string, fail: Fail) => {
    const dates = targets;
    const result = await guarded(id, fail, {leave: {dates}}, LEAVE_CLASH, () => addLeaveDates(id, dates, ''));
    if (!result) return false;
    // Removing takes a range, so it undoes only an unbroken run whose days were all new.
    const [run, ...others] = contiguous(dates);
    const whole = run && others.length === 0 && result.count === dates.length ? run : undefined;
    return {
      text: result.count ? 'Leave added. Customers can no longer book those days.' : 'Those days were already on leave.',
      undo: whole && {scope: 'hours' as const, send: () => removeLeave(id, whole.from, whole.to)},
    };
  };

  const putRules = (id: string, fail: Fail, next: Rules) => direct(fail, () => saveRules(id, stylist.rules.version, next));
  const currentRules: Rules = {interval: stylist.rules.interval, ...savedRules};

  const save = async () => {
    if (!canSave) return false;
    return run('hours', 'hours', async (id, fail) => {
      if (hoursWanted) pinHours();
      let done: Notice | false;
      if (hoursWanted) {
        // A new slot interval goes with the hours, in the same request.
        const slots = intervalDirty ? interval : undefined;
        done = closing ? await closeDates(id, fail)
          : weekly ? await saveWeekly(id, fail, proposedWeek, slots)
          : await saveDates(id, fail, targets, rangesFromRule(rule), slots);
      } else {
        const result = await putRules(id, fail, {...currentRules, interval});
        if (result) patch(id, (s) => ({rules: {...s.rules, interval, version: result.version}}));
        done = result && {text: 'Availability saved.', undo: result.changed ? {scope: 'hours', send: () => saveRules(id, result.version, currentRules)} : undefined};
      }
      if (!done) return false;
      setDraft(null);
      setIntervalDraft(null);
      setPending(null);
      await reload();
      say(done.text, done.undo);
      return true;
    });
  };

  const finishHours = async (done: Notice | false) => {
    if (!done) return false;
    setDraft(null);
    setPending(null);
    await reload();
    say(done.text, done.undo);
    return true;
  };
  const resetDate = () => {
    if (!ready || dirty || !hasOwnHours || date < today) return;
    void run('reset', 'hours', async (id, fail) => {
      const done = await saveDates(id, fail, [date], null);
      return finishHours(done && {...done, text: 'Date is back on the weekly schedule.'});
    });
  };
  const resetToSalonHours = () => {
    if (!ready || dirty) return;
    void run('salon', 'hours', async (id, fail) => finishHours(await saveWeekly(id, fail, null)));
  };

  const submitBlock = () => {
    if (blockInvalid || !ready) return;
    const {from: first, to: last, reason} = block;
    const span = {from: first, to: last, start: toMinutes(block.start), end: toMinutes(block.end)};
    void run('leave', 'leave', async (id, fail) => {
      setBlockDraft(block);
      if (block.allDay) {
        const days = {from: first, to: last};
        const result = await guarded(id, fail, {leave: days}, LEAVE_CLASH, () => addLeave(id, first, last, reason));
        if (!result) return false;
        setBlockDraft(null);
        await reload();
        say(
          result.count ? 'Leave added. Customers can no longer book those days.' : 'Those days were already on leave.',
          // Removing the range would also remove days that were on leave before.
          result.count === daysBetween(first, last).length ? {scope: 'leave', send: () => removeLeave(id, first, last)} : undefined,
        );
        return true;
      }
      const result = await guarded(id, fail, {block: span}, BLOCK_CLASH, () => addBlock(id, span, reason));
      if (!result) return false;
      setBlockDraft(null);
      await reload();
      const {groupId} = result;
      say(
        result.count ? 'Time blocked. Customers can no longer book it.' : 'That time was already blocked.',
        result.count && groupId ? {scope: 'leave', send: () => removeBlock(id, groupId)} : undefined,
      );
      return true;
    });
  };

  const dropLeave = (item: LeaveBlock) =>
    void run(`remove:leave:${item.from}`, 'leave', async (id, fail) => {
      const result = await direct(fail, () => removeLeave(id, item.from, item.to));
      if (!result) return false;
      await reload();
      say(
        result.count ? 'Leave removed.' : 'That leave was already removed.',
        result.count === daysBetween(item.from, item.to).length ? {scope: 'leave', send: () => addLeave(id, item.from, item.to, item.reason)} : undefined,
      );
      return true;
    });

  const dropBlock = (item: BlockGroup) =>
    void run(`remove:${item.groupId}`, 'leave', async (id, fail) => {
      const result = await direct(fail, () => removeBlock(id, item.groupId));
      if (!result) return false;
      await reload();
      // The whole block is read, even past the loaded dates. It goes back only if unbroken and still allowed.
      const whole = result.count === item.days && daysBetween(item.from, item.to).length === item.days
        && item.from >= today && !(item.from === today && item.end <= data.nowMinute);
      say(
        result.count ? 'Block removed.' : 'That block was already removed.',
        whole ? {scope: 'leave', send: () => addBlock(id, {from: item.from, to: item.to, start: item.start, end: item.end}, item.reason)} : undefined,
      );
      return true;
    });

  const submitRules = () => {
    if (!canSaveRules) return;
    const next: Rules = {interval: stylist.rules.interval, notice: rules.notice, accepts: rules.accepts, excluded: rules.excluded};
    void run('rules', 'rules', async (id, fail) => {
      setRulesDraft(rules);
      const result = await putRules(id, fail, next);
      if (!result) return false;
      patch(id, () => ({rules: {...next, version: result.version}}));
      setRulesDraft(null);
      await reload();
      say(
        result.changed ? 'Booking rules saved.' : 'These rules were already saved.',
        result.changed ? {scope: 'rules', send: () => saveRules(id, result.version, currentRules)} : undefined,
      );
      return true;
    });
  };

  const undo = () => {
    const last = notice?.undo;
    if (!last) return;
    void run('undo', last.scope, async (_id, fail) => {
      const result = await last.send();
      if (!result.ok) {
        await reload();
        return fail(result.status === 409
          ? {...result, message: result.code === 'stale_version' ? 'This was changed somewhere else since, so it was not undone.' : 'This could not be undone: an appointment or another change is in the way.'}
          : result);
      }
      setDraft(null);
      await reload();
      say('Change undone.');
      return true;
    });
  };

  const toggleStylistsCanEdit = () => {
    if (!ready) return;
    const next = !data.stylistsCanEdit;
    void exclusive('settings', 'settings', (on) => setSalonSaving(on ? 'switch' : null), async (fail) => {
      const result = await saveSettings({stylistsCanEdit: next});
      if (!result.ok) return fail(result);
      setLoaded((before) => before && {...before, data: {...before.data, stylistsCanEdit: next}});
      await reload();
      say(next ? 'Stylists can edit their own availability.' : 'Only you can edit availability now.');
      return true;
    });
  };

  const saveWindow = () => {
    if (!ready || !windowDirty) return;
    const weeks = chosenWeeks;
    void exclusive('settings', 'window', (on) => setSalonSaving(on ? 'window' : null), async (fail) => {
      setWindowDraft({weeks});
      const result = await saveSettings({advanceWeeks: weeks});
      if (!result.ok) return fail(result);
      setLoaded((before) => before && {...before, data: {...before.data, advanceBooking: {...before.data.advanceBooking, weeks}}});
      setWindowDraft(null);
      // Read again: the preview follows the new window.
      await reload();
      say(result.changed ? 'Booking window saved.' : 'This was already saved.');
      return true;
    });
  };

  const recheck = async () => {
    if (locks.current.has('reload')) return;
    locks.current.add('reload');
    if (await reload()) setProblem(null);
    locks.current.delete('reload');
  };

  const week = daysBetween(weekStart(date), addDays(weekStart(date), 6));
  const month = daysBetween(monthStart(date), addDays(addMonths(date, 1), -1));
  const bookings = data.bookings.filter((b) => b.stylistId === stylist.id);

  return {
    data, hasData: loaded !== null, today, canWrite, ready, failure: failed ? failure : null,
    stylist, branches, branchId, team, date, view, tab, week, month,
    rule, saved: saved.rule, extraBreaks: saved.extra, hasOwnHours, dirty, invalid, canSave, summary,
    scope, scopeDays, targets, interval, intervalDirty,
    rules, rulesDirty, rulesInvalid, canSaveRules,
    block, blockInvalid, saving, salonSaving, chosenWeeks, chosenWindow, windowDirty, unsure, locked, notice, problem, pending,
    serviceId, broken, unsaved, closedByDraft,
    preview: preview && preview.key === previewKey ? preview.result : null,
    dayBookings: bookings.filter((b) => b.date === date).sort((a, b) => a.start - b.start),
    bookingsOn: (day: DateKey) => bookings.filter((b) => b.date === day).length,
    blockGroups: groupBlocks(stylist.blocks).filter((g) => g.to >= today),
    move, setView, setServiceId, save, resetDate, resetToSalonHours, submitBlock, submitRules, dropLeave, dropBlock, undo, toggleStylistsCanEdit, saveWindow, recheck,
    shift: (step: 1 | -1) => move({date: view === 'Month' ? addMonths(date, step) : addDays(date, view === 'Week' ? 7 * step : step)}),
    setTab: (next: Tab) => {
      setTabState(next);
      setNotice(null);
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
    pickInterval: (minutes: number) => {
      setIntervalDraft(minutes);
      clearMessages();
    },
    setScope: (next: Scope) => {
      setScope(next);
      clearMessages();
    },
    toggleDay: (day: number) => {
      setScopeDays(scopeDays.includes(day) ? scopeDays.filter((d) => d !== day) : [...scopeDays, day].sort());
      clearMessages();
    },
    discard: () => {
      setDraft(null);
      setIntervalDraft(null);
      clearMessages();
    },
    editBlock: (change: Partial<BlockDraft>) => {
      setBlockDraft({...block, ...change});
      clearMessages();
    },
    editRules: (change: Partial<RulesDraft>) => {
      setRulesDraft({...rules, ...change});
      clearMessages();
    },
    pickWeeks: (weeks: number | null) => {
      setWindowDraft({weeks});
      clearMessages();
    },
    dismiss: () => setNotice(null),
  };
}
