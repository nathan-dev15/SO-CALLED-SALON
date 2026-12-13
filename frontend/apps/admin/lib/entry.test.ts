import {describe, expect, it, vi} from 'vitest';
import {validEntry} from './entry';

const token = 'a1'.repeat(32);

describe('admin entry token', () => {
  it('accepts the configured token', () => {
    vi.stubEnv('ADMIN_ENTRY_TOKEN', token);
    expect(validEntry(token)).toBe(true);
  });

  it.each([
    ['a different token', 'b2'.repeat(32)],
    ['a shorter value', token.slice(0, -2)],
    ['a non-hex value', 'z'.repeat(64)],
    ['an empty value', ''],
  ])('refuses %s', (_label, entry) => {
    vi.stubEnv('ADMIN_ENTRY_TOKEN', token);
    expect(validEntry(entry)).toBe(false);
  });

  it.each([
    ['the token wrapped in an array', [token]],
    ['an object', {}],
    ['a number', 1],
    ['nothing', undefined],
    ['null', null],
  ])('refuses %s without throwing', (_label, entry) => {
    vi.stubEnv('ADMIN_ENTRY_TOKEN', token);
    expect(validEntry(entry)).toBe(false);
  });

  it('refuses every value when no token is configured', () => {
    vi.stubEnv('ADMIN_ENTRY_TOKEN', undefined);
    expect(validEntry(token)).toBe(false);
    expect(validEntry('')).toBe(false);
  });

  it('refuses a weak configured token even when the value matches', () => {
    vi.stubEnv('ADMIN_ENTRY_TOKEN', 'letmein');
    expect(validEntry('letmein')).toBe(false);
  });
});
