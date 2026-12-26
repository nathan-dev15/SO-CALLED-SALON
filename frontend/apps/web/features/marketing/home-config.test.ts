import {describe, expect, it, vi} from 'vitest';
import {themeCss} from './home-config';

vi.mock('next/headers', () => ({headers: async () => new Headers()}));

describe('themeCss', () => {
  it('keeps the default accent readable as it is', () => {
    expect(themeCss('#d9f76e')).toBe('.home-themed[data-accent="#d9f76e"]{--home-accent:#d9f76e;--home-on-accent:#20231f;--home-accent-on-dark:#d9f76e}\n');
  });

  it('puts white text on a dark accent, and keeps the default on dark backgrounds', () => {
    expect(themeCss('#123')).toBe('.home-themed[data-accent="#123"]{--home-accent:#123;--home-on-accent:#ffffff;--home-accent-on-dark:#d9f76e}\n');
  });
});
