import {describe, expect, it} from 'vitest';
import {BLANK, istDate, istDateTime, money} from './format';

// A formatter may put a non-breaking space between symbol and digits; the reader sees one space either way.
const plain = (text: string) => text.replace(/\s/g, ' ');

describe('money', () => {
  it('groups rupees the Indian way and leads with the rupee sign', () => {
    expect(plain(money(300000))).toBe('₹3,00,000');
    expect(plain(money(4800))).toBe('₹4,800');
    expect(plain(money(0))).toBe('₹0');
  });

  it('shows paise only when the amount has them', () => {
    expect(plain(money(1234.5))).toBe('₹1,234.50');
    expect(plain(money(1234))).toBe('₹1,234');
  });

  it('keeps a refund readable as a negative amount', () => {
    expect(plain(money(-2500))).toBe('-₹2,500');
  });

  it('takes another currency for the rare non-Indian price', () => {
    expect(plain(money(1200, 'USD'))).toBe('$1,200');
  });

  it('shows a dash rather than NaN when the amount is not a number', () => {
    expect(money(Number.NaN)).toBe(BLANK);
    expect(money(Number.POSITIVE_INFINITY)).toBe(BLANK);
  });
});

describe('istDate and istDateTime', () => {
  it('reads an instant in Asia/Kolkata, which can land on the next day', () => {
    expect(istDate('2026-12-25T18:45:00Z')).toBe('26 Dec 2026');
    expect(plain(istDateTime('2026-12-25T18:45:00Z'))).toBe('26 Dec 2026, 12:15 am');
  });

  it('formats an afternoon appointment in the same way the prototype does', () => {
    expect(plain(istDateTime('2026-12-25T09:00:00Z'))).toBe('25 Dec 2026, 2:30 pm');
  });

  it('reads a date-only value as the day the API means', () => {
    expect(istDate('2026-01-05')).toBe('5 Jan 2026');
  });

  it('does not depend on the machine running in India', () => {
    const before = process.env.TZ;
    process.env.TZ = 'America/New_York';
    try {
      expect(istDate('2026-12-25T18:45:00Z')).toBe('26 Dec 2026');
    } finally {
      process.env.TZ = before;
    }
  });

  it('shows a dash for a value that is not a date', () => {
    expect(istDate('')).toBe(BLANK);
    expect(istDate('tomorrow')).toBe(BLANK);
    expect(istDateTime('2026-13-45T99:99:99Z')).toBe(BLANK);
  });
});
