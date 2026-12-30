import {describe, expect, it} from 'vitest';
import {applyRule, checkDay, checkLeave, checkWeek, dayRule, defaultDay, groupLeave, openMinutes, rangesFromRule, sameHours} from './schedule';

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
