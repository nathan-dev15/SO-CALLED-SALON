import {describe, expect, test} from 'vitest';
import {checkStep, headline, money, savingFor, stateOf} from './rules';
import type {Offer} from './types';

const base: Offer = {
  id: 'test',
  name: 'Test Offer',
  serviceIds: ['s1'],
  kind: 'percent',
  value: 20,
  start: '2027-01-01',
  end: '2027-01-31',
  stylistId: null,
  from: '09:00',
  until: '20:00',
  active: true,
  blocked: false,
};

describe('stateOf', () => {
  test('returns Live for an active offer within dates', () => {
    expect(stateOf(base, '2027-01-15')).toBe('Live');
  });

  test('returns Scheduled for a future active offer', () => {
    expect(stateOf(base, '2026-12-25')).toBe('Scheduled');
  });

  test('returns Paused for an inactive offer within dates', () => {
    expect(stateOf({...base, active: false}, '2027-01-15')).toBe('Paused');
  });

  test('returns Ended for an offer past its end date', () => {
    expect(stateOf(base, '2027-02-01')).toBe('Ended');
  });

  test('returns Blocked for a blocked offer', () => {
    expect(stateOf({...base, blocked: true}, '2027-01-15')).toBe('Blocked');
  });
});

describe('savingFor', () => {
  test('computes percent saving correctly', () => {
    expect(savingFor({...base, kind: 'percent', value: 20}, 500)).toBe(100);
  });

  test('computes amount saving correctly', () => {
    expect(savingFor({...base, kind: 'amount', value: 50}, 500)).toBe(50);
  });

  test('computes set-price saving correctly', () => {
    expect(savingFor({...base, kind: 'set-price', value: 400}, 500)).toBe(100);
  });

  test('returns 0 when value is 0', () => {
    expect(savingFor({...base, value: 0}, 500)).toBe(0);
  });

  test('returns 0 when value is null', () => {
    expect(savingFor({...base, value: null}, 500)).toBe(0);
  });
});

describe('headline', () => {
  test('returns percent text', () => {
    expect(headline({...base, kind: 'percent', value: 20})).toBe('20% off');
  });

  test('returns amount text', () => {
    expect(headline({...base, kind: 'amount', value: 50})).toBe('₹50 off');
  });

  test('returns set-price text', () => {
    expect(headline({...base, kind: 'set-price', value: 399})).toBe('Only ₹399');
  });

  test('returns dash when no value', () => {
    expect(headline({...base, value: null})).toBe('–');
  });
});

describe('checkStep', () => {
  test('step 1 rejects empty serviceIds', () => {
    expect(checkStep({...base, serviceIds: []}, 1, 500)).toBe('Choose at least one service.');
  });

  test('step 1 passes with services', () => {
    expect(checkStep(base, 1, 500)).toBeNull();
  });

  test('step 2 rejects zero value', () => {
    expect(checkStep({...base, value: 0}, 2, 500)).toBe('Enter a discount above zero.');
  });

  test('step 2 rejects percent over 100', () => {
    expect(checkStep({...base, kind: 'percent', value: 150}, 2, 500)).toBe("The percentage can't be more than 100.");
  });

  test('step 2 rejects amount >= regular price', () => {
    const result = checkStep({...base, kind: 'amount', value: 500}, 2, 500);
    expect(result).toContain('The discount must be less than');
  });

  test('step 2 rejects set-price >= regular price', () => {
    const result = checkStep({...base, kind: 'set-price', value: 600}, 2, 500);
    expect(result).toContain('The offer price must be lower than');
  });

  test('step 3 rejects end before start', () => {
    expect(checkStep({...base, start: '2027-02-01', end: '2027-01-01'}, 3, 500)).toBe(
      'The last day must be on or after the first day.',
    );
  });

  test('step 3 rejects hours ending before start', () => {
    expect(checkStep({...base, from: '17:00', until: '09:00'}, 3, 500)).toBe(
      'The offer hours must end after they start.',
    );
  });

  test('step 4 rejects empty name', () => {
    expect(checkStep({...base, name: ''}, 4, 500)).toBe('Give the offer a name.');
  });

  test('step 4 rejects whitespace-only name', () => {
    expect(checkStep({...base, name: '   '}, 4, 500)).toBe('Give the offer a name.');
  });
});

describe('money', () => {
  test('formats INR with ₹ symbol', () => {
    expect(money(1500)).toBe('₹1,500');
  });

  test('formats small amounts', () => {
    expect(money(50)).toBe('₹50');
  });
});
