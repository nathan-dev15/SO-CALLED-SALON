import {describe, expect, it} from 'vitest';
import {BOOKED_MESSAGE, confirmDisabled, dropRequestKey, releaseOutcome} from './hold-flow';

describe('releaseOutcome', () => {
  it('clears quietly after a real release', () => {
    expect(releaseOutcome(true, 80)).toEqual({clear: true, message: '', linkToAppointments: false});
  });
  it('says the appointment is booked when time is left and nothing was released (M8)', () => {
    expect(releaseOutcome(false, 80)).toEqual({clear: true, message: BOOKED_MESSAGE, linkToAppointments: true});
  });
  it('links to the appointment list when the hold ran out, as a timed-out confirm may have booked (M7)', () => {
    expect(releaseOutcome(false, 0)).toEqual({clear: true, message: '', linkToAppointments: true});
  });
});

describe('confirm button', () => {
  it('stays usable at 0 seconds and only waits for a running request (M7)', () => {
    expect(confirmDisabled(false)).toBe(false);
    expect(confirmDisabled(true)).toBe(true);
  });
});

describe('dropRequestKey (M9)', () => {
  it.each([[409, true], [422, true], [429, false], [500, false], [503, false], [undefined, false]])('status %s -> %s', (status, drop) => {
    expect(dropRequestKey(status)).toBe(drop);
  });
});
