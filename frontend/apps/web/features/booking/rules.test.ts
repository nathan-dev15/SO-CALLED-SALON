import {describe, expect, it} from 'vitest';
import type {Appointment} from './model';
import {atUpcomingLimit, idsForNames, namesForIds, overlapMessage, overlapsOther, priceNote, ruleMessage, sameServices, statusLabel, upcomingLimitMessage} from './rules';

const NOW = Date.parse('2027-01-01T00:00:00Z');
const at = (n: number, extra: Partial<Appointment> = {}): Appointment => ({
  id: `a${n}`, salon_id: 's', salon_name: 'Salon', status: 'confirmed', total: 500, can_cancel: true, can_reschedule: true,
  start: `2027-02-0${n}T10:00:00+05:30`, end: `2027-02-0${n}T10:30:00+05:30`, ...extra,
});

describe('upcoming limit (rule 4)', () => {
  it('is reached at five upcoming bookings', () => {
    expect(atUpcomingLimit([1, 2, 3, 4].map(n => at(n)), NOW)).toBe(false);
    expect(atUpcomingLimit([1, 2, 3, 4, 5].map(n => at(n)), NOW)).toBe(true);
  });
  it('ignores cancelled and past bookings', () => {
    const list = [1, 2, 3, 4].map(n => at(n));
    list.push(at(5, {status: 'cancelled'}), at(6, {start: '2026-01-01T10:00:00+05:30'}));
    expect(atUpcomingLimit(list, NOW)).toBe(false);
  });
  it('has a plain message', () => expect(upcomingLimitMessage).toMatch(/5 upcoming appointments/));
});

describe('overlap (rule 1)', () => {
  const list = [at(1), at(2)];
  const slot = (start: string, end: string) => ({start, end});
  it('detects an overlapping slot', () => {
    expect(overlapsOther(list, slot('2027-02-01T10:15:00+05:30', '2027-02-01T10:45:00+05:30'), undefined, NOW)).toBe(true);
  });
  it('allows a slot that only touches', () => {
    expect(overlapsOther(list, slot('2027-02-01T10:30:00+05:30', '2027-02-01T11:00:00+05:30'), undefined, NOW)).toBe(false);
  });
  it('ignores the appointment being rescheduled', () => {
    expect(overlapsOther(list, slot('2027-02-01T10:00:00+05:30', '2027-02-01T10:30:00+05:30'), 'a1', NOW)).toBe(false);
  });
  it('maps the server code to the message', () => {
    expect(ruleMessage('own_booking_overlap')).toBe(overlapMessage);
    expect(ruleMessage('other')).toBeUndefined();
  });
});

describe('price note (rule 2)', () => {
  const original = ['Cut', 'Dye'];
  it('compares service sets without order', () => expect(sameServices(['b', 'a'], ['a', 'b'])).toBe(true));
  it('keeps the old price for the same services', () => expect(priceNote(original, ['Dye', 'Cut'], 900)).toContain('original price of ₹900'));
  it('writes the old price like every other price', () => expect(priceNote(original, ['Dye', 'Cut'], 1250.5)).toContain('original price of ₹1,250.50 applies'));
  it('uses current prices when services change', () => expect(priceNote(original, ['Cut'], 900)).toContain('today'));
});

describe('appointment status as the customer reads it', () => {
  it.each([
    ['confirmed', 'Confirmed'],
    ['completed', 'Completed'],
    ['cancelled', 'Cancelled'],
    ['no_show', 'No-show'],
    ['awaiting_payment', 'Awaiting payment'],
  ])('shows %s as "%s"', (status, text) => expect(statusLabel(status)).toBe(text));
});

describe('mapping service ids and names against the salon catalogue (M3)', () => {
  const catalog = [{id: 'cut', name: 'Cut'}, {id: 'dye', name: 'Dye'}];
  it('maps booked service names to the catalogue ids, dropping any no longer offered', () =>
    expect(idsForNames(['Dye', 'Cut', 'Retired'], catalog)).toEqual(['dye', 'cut']));
  it('maps chosen ids back to names', () => expect(namesForIds(['cut', 'dye'], catalog)).toEqual(['Cut', 'Dye']));
});
