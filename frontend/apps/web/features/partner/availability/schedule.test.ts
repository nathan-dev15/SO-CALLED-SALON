import {describe, expect, it} from 'vitest';
import {applyRule, checkBlock, checkDay, checkLeave, checkReason, contiguous, scopeDates, checkWeek, dayRule, defaultDay, groupLeave, openMinutes, rangesFromRule, sameHours} from './schedule';

const r = (weekday: number, start: number, end: number) => ({weekday, start, end});
const spans = (ranges: {start: number; end: number}[]) => ranges.map(({start, end}) => [start, end]);

describe('stored ranges and the form', () => {
  it.each([
    ['closed', [], []],
    ['one session', [r(1, 540, 1080)], [[540, 1080]]],
    ['lunch as the gap', [r(1, 540, 780), r(1, 840, 1200)], [[540, 780], [840, 1200]]],
    ['lunch and an extra break', [r(1, 540, 780), r(1, 840, 960), r(1, 975, 1200)], [[540, 780], [840, 960], [975, 1200]]],
    ['an evening only', [r(1, 840, 1200)], [[840, 1200]]],
  ])('keeps %s through the form and back', (_name, stored, expected) => {
    const {rule, extra} = dayRule(stored, 1);
    expect(extra).toBe(false);
    expect(spans(rangesFromRule(rule))).toEqual(expected);
  });

  it('reads the gap nearest 1 PM as lunch, the other as the extra break', () => {
    const {rule} = dayRule([r(1, 540, 660), r(1, 675, 780), r(1, 840, 1200)], 1);
    expect(rule.lunch).toEqual({on: true, start: '13:00', end: '14:00'});
    expect(rule.rest).toEqual({on: true, start: '11:00', end: '11:15'});
    expect(spans(rangesFromRule(rule))).toEqual([[540, 660], [675, 780], [840, 1200]]);
  });

  it('flags a day with more breaks than the form holds', () => {
    expect(dayRule([r(1, 540, 600), r(1, 610, 700), r(1, 710, 800), r(1, 810, 900)], 1).extra).toBe(true);
  });

  it('cuts a break out of a session and joins sessions that touch', () => {
    const rule = {...defaultDay(), lunch: {on: false, start: '13:00', end: '14:00'}, evening: {on: true, start: '13:00', end: '20:00'}};
    expect(spans(rangesFromRule(rule))).toEqual([[540, 1200]]);
  });

  it('changes only the chosen weekdays', () => {
    const week = [r(1, 540, 1080), r(2, 600, 700), r(2, 710, 720)];
    const next = applyRule(week, {...defaultDay(), evening: {on: false, start: '14:00', end: '20:00'}}, [1, 3]);
    expect(next).toEqual([r(1, 540, 780), r(2, 600, 700), r(2, 710, 720), r(3, 540, 780)]);
    expect(sameHours(week, [...week].reverse())).toBe(true);
    expect(sameHours(week, next)).toBe(false);
    expect(openMinutes(next.slice(0, 1))).toBe(240);
  });

  it.each([
    [{morning: {on: true, start: '13:00', end: '09:00'}}, /Morning session: the end time/],
    [{morning: {on: true, start: '', end: '09:00'}}, /Morning session: the end time/],
    [{morning: {on: false, start: '09:00', end: '13:00'}, evening: {on: false, start: '14:00', end: '20:00'}}, /Turn on a session/],
    [{evening: {on: true, start: '12:00', end: '20:00'}}, /must not overlap/],
    [{lunch: {on: true, start: '08:00', end: '21:00'}}, /no open time/],
  ])('refuses %o', (change, message) => {
    expect(checkDay({...defaultDay(), ...change})).toMatch(message);
  });

  it('limits a week to 28 ranges and refuses a week with every day closed', () => {
    const ranges = (count: number) => Array.from({length: count}, (_, i) => r((i % 7) + 1, i * 30, i * 30 + 10));
    expect(checkWeek(ranges(28))).toBeNull();
    expect(checkWeek(ranges(29))).toMatch(/too many breaks/);
    expect(checkWeek([])).toMatch(/every day closed/);
  });

  it.each([
    ['2026-12-30', '2026-12-30', null],
    ['2027-12-31', '2027-12-31', null],
    ['2026-12-29', '2026-12-30', /in the past/],
    ['2027-12-31', '2028-01-01', /366 days/],
    ['2027-01-05', '2027-01-04', /on or after the first/],
    ['', '2027-01-04', /on or after the first/],
    ['2027-01-01', '2027-03-03', null],
    ['2027-01-01', '2027-03-04', /62 days/],
  ])('checks leave from %s to %s', (from, to, message) => {
    const found = checkLeave(from, to, '2026-12-30');
    if (message) expect(found).toMatch(message);
    else expect(found).toBeNull();
  });

  it('groups consecutive leave days with one reason', () => {
    expect(groupLeave([{date: '2027-01-02', reason: 'Trip'}, {date: '2027-01-01', reason: 'Trip'}, {date: '2027-01-03', reason: ''}, {date: '2027-01-05', reason: ''}])).toEqual([
      {from: '2027-01-01', to: '2027-01-02', reason: 'Trip'},
      {from: '2027-01-03', to: '2027-01-03', reason: ''},
      {from: '2027-01-05', to: '2027-01-05', reason: ''},
    ]);
  });
});

describe('scope, blocks and reasons', () => {
  it('takes the chosen weekdays from today to a year ahead', () => {
    const all = [1, 2, 3, 4, 5, 6, 7];
    expect(scopeDates('date', '2026-12-29', [], '2026-12-30')).toEqual([]);
    expect(scopeDates('week', '2026-12-31', [1, 3, 4, 7], '2026-12-30')).toEqual(['2026-12-30', '2026-12-31', '2027-01-03']);
    expect(scopeDates('month', '2027-01-15', all, '2026-12-30')).toHaveLength(31);
    expect(scopeDates('month', '2027-12-15', all, '2026-12-30')).toHaveLength(31);
    expect(scopeDates('date', '2028-01-01', all, '2026-12-30')).toEqual([]);
  });

  const every = [1, 2, 3, 4, 5, 6, 7];
  it.each([
    ['week', '2026-12-01', '2026-11-30', '2026-11-30', '2026-12-06', 7],
    ['month', '2026-11-30', '2026-11-30', '2026-11-30', '2026-11-30', 1],
    ['week', '2027-01-01', '2026-12-31', '2026-12-31', '2027-01-03', 4],
    ['month', '2027-01-01', '2026-12-31', '2027-01-01', '2027-01-31', 31],
    ['month', '2026-12-31', '2026-12-31', '2026-12-31', '2026-12-31', 1],
  ] as const)('takes the %s of %s on %s across a month or year end', (scope, date, today, first, last, count) => {
    const dates = scopeDates(scope, date, every, today);
    expect([dates[0], dates.at(-1), dates.length]).toEqual([first, last, count]);
  });

  it('groups dates into unbroken ranges', () => {
    expect(contiguous(['2026-12-31', '2027-01-01', '2027-01-03'])).toEqual([{from: '2026-12-31', to: '2027-01-01'}, {from: '2027-01-03', to: '2027-01-03'}]);
  });

  const block = {from: '2026-12-30', to: '2026-12-31', start: '09:00', end: '10:00', reason: ''};
  it.each([
    [{}, 599, null],
    [{}, 600, /after the present time/],
    [{from: '2026-12-31'}, 600, null],
    [{end: '09:00'}, 0, /end time must be after/],
    [{start: ''}, 0, /end time must be after/],
    [{from: '2026-12-29'}, 0, /in the past/],
    [{to: '2027-03-02'}, 0, /62 days/],
    [{reason: 'a\0b'}, 0, /cannot be saved/],
  ])('checks a block %o at minute %i', (change, now, message) => {
    const found = checkBlock({...block, ...change}, '2026-12-30', now);
    if (message) expect(found).toMatch(message);
    else expect(found).toBeNull();
  });

  it('limits a reason to 80 characters', () => {
    expect(checkReason(` ${'x'.repeat(80)} `)).toBeNull();
    expect(checkReason('x'.repeat(81))).toMatch(/80/);
  });
});
