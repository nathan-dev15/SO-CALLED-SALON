import {describe, expect, it} from 'vitest';
import {daysBefore, indiaToday, monthStart, series} from './series';

const row = (period: string, bookings: number, revenue = '0.00') => ({id: period, values: {period, bookings, revenue, new_salons: 0}});

describe('report series', () => {
  it('takes the day in India, not in UTC', () => {
    expect(indiaToday(new Date('2026-12-26T20:00:00Z'))).toBe('2026-12-27');
  });

  it('steps back over month and year ends', () => {
    expect(daysBefore('2027-01-01', 1)).toBe('2026-12-31');
    expect(monthStart('2027-01-15', 2)).toBe('2026-11-01');
  });

  it('gives 14 days with the gaps as zero', () => {
    const points = series([row('2026-12-27', 3), row('2026-12-01', 9)], 'day', 'bookings', '2026-12-27');
    expect(points).toHaveLength(14);
    expect(points.at(-1)!.value).toBe(3);
    expect(points.reduce((sum, p) => sum + p.value, 0)).toBe(3);
  });

  it('adds days into weeks that start on Monday', () => {
    // 21 Dec 2026 is a Monday.
    const points = series([row('2026-12-20', 1), row('2026-12-21', 2), row('2026-12-27', 4)], 'week', 'bookings', '2026-12-27');
    expect(points).toHaveLength(8);
    expect(points.slice(-2).map((p) => p.value)).toEqual([1, 6]);
  });

  it('adds days into months, for the chosen measure', () => {
    const points = series([row('2026-11-05', 1, '100.50'), row('2026-12-05', 1, '200.00'), row('2026-12-06', 1, '50.00')], 'month', 'revenue', '2026-12-27');
    expect(points).toHaveLength(6);
    expect(points.slice(-2).map((p) => p.value)).toEqual([100.5, 250]);
  });
});
