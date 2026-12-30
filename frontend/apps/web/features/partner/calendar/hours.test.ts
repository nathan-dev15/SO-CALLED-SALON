import {describe, expect, it} from 'vitest';
import {monthWeeks, toSalonTime} from './dates';
import {gridSpan, shades} from './hours';

const hours = [{weekday: 1, start: 570, end: 780}, {weekday: 1, start: 840, end: 1080}, {weekday: 1, start: 1110, end: 1200}];

describe('opening hours', () => {
  it('covers opening hours and bookings in whole hours', () => {
    expect(gridSpan(hours, [{start: 1230, end: 1290}])).toEqual({start: 540, end: 1320});
    expect(gridSpan([], [])).toEqual({start: 540, end: 1200});
  });

  it('shades closed time and every gap between ranges', () => {
    expect(shades(hours, 1, {start: 540, end: 1260}).map((s) => `${s.label} ${s.start}-${s.end}`)).toEqual(['Closed 540-570', 'Break 780-840', 'Break 1080-1110', 'Closed 1200-1260']);
    expect(shades(hours, 7, {start: 540, end: 1200})).toEqual([{start: 540, end: 1200, label: 'Closed'}]);
    expect(shades([], 1, {start: 540, end: 1200})).toEqual([]);
  });
});

describe('salon dates', () => {
  it('reads an instant in Asia/Kolkata', () => {
    expect(toSalonTime('2026-12-31T18:30:00Z')).toEqual({date: '2027-01-01', minutes: 0});
  });

  it('covers a month with whole weeks', () => {
    expect(monthWeeks('2027-02-14')).toEqual({from: '2027-02-01', to: '2027-02-28'});
    expect(monthWeeks('2026-12-30')).toEqual({from: '2026-11-30', to: '2027-01-03'});
  });
});
