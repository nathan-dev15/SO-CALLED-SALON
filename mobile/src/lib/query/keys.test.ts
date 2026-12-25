/**
 * The namespace rule is a collision rule, so it is worth a test: if someone moves a key
 * into the wrong domain, this fails rather than a conflict appearing in a later sprint.
 */

import { qk } from './keys';

describe('the query-key factory', () => {
  it("puts Kavya's keys under her own domains", () => {
    expect(qk.salons.list({})[0]).toBe('salons');
    expect(qk.salons.detail('s-1')[0]).toBe('salons');
    expect(qk.booking.availability({ salonId: 's-1', serviceIds: ['x'], stylistId: null, date: '2027-01-15' })[0]).toBe('booking');
    expect(qk.customer.appointments()[0]).toBe('customer');
  });

  it("puts Manoj's keys under his own domains", () => {
    expect(qk.partner.dashboard()[0]).toBe('partner');
    expect(qk.partner.customers()[0]).toBe('partner');
    expect(qk.partner.calendar({ from: '2027-01-01', to: '2027-01-07' })[0]).toBe('partner');
    expect(qk.stylist.dashboard()[0]).toBe('stylist');
  });

  it('distinguishes two dates, so a day view cannot show yesterday from cache', () => {
    expect(qk.partner.appointments({ date: '2027-01-15' })).not.toEqual(
      qk.partner.appointments({ date: '2027-01-16' }),
    );
  });

  it('carries no tenant or salon id of the device\'s choosing in a partner key', () => {
    const keys = [
      qk.partner.dashboard(),
      qk.partner.appointments({ date: '2027-01-15' }),
      qk.partner.workingHours(),
      qk.partner.salon(),
    ];

    for (const key of keys) {
      expect(JSON.stringify(key)).not.toMatch(/tenant/i);
    }
  });

  it('nests every key under a prefix that can be invalidated as a group', () => {
    expect(qk.partner.dashboard().slice(0, 1)).toEqual(qk.partner.all());
    expect(qk.customer.profile().slice(0, 1)).toEqual(qk.customer.all());
  });
});
