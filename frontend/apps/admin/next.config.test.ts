import {describe, expect, it, vi} from 'vitest';
import config from './next.config';

const headersIn = async (mode: 'production' | 'development') => {
  vi.stubEnv('NODE_ENV', mode);
  const [rule] = await config.headers!();
  return Object.fromEntries(rule.headers.map((h) => [h.key, h.value]));
};

describe('admin development logging', () => {
  it('prints neither request lines nor server function arguments, which hold the private entry token', () => {
    expect(config.logging).toEqual({incomingRequests: false, serverFunctions: false});
  });
});

describe('admin security headers', () => {
  it('send HSTS, a Permissions-Policy and the existing headers in production', async () => {
    const headers = await headersIn('production');
    expect(headers['Strict-Transport-Security']).toBe('max-age=63072000; includeSubDomains');
    expect(headers['Permissions-Policy']).toBe('camera=(), microphone=(), geolocation=(), payment=(), usb=()');
    expect(headers).toMatchObject({'Referrer-Policy': 'no-referrer', 'X-Frame-Options': 'DENY', 'Cross-Origin-Opener-Policy': 'same-origin', 'X-Robots-Tag': 'noindex, nofollow', 'Cache-Control': 'no-store'});
  });

  it('leave HSTS out in development', async () => {
    expect((await headersIn('development'))['Strict-Transport-Security']).toBeUndefined();
  });

  it('leave the Content-Security-Policy to the proxy, so there is only one', async () => {
    expect((await headersIn('production'))['Content-Security-Policy']).toBeUndefined();
  });
});
