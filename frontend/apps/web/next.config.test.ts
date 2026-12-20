import {describe, expect, it, vi} from 'vitest';
import config from './next.config';

const headersIn = async (mode: 'production' | 'development') => {
  vi.stubEnv('NODE_ENV', mode);
  const [rule] = await config.headers!();
  return {source: rule.source, headers: Object.fromEntries(rule.headers.map((h) => [h.key, h.value]))};
};

describe('web security headers', () => {
  it('apply to every path', async () => {
    expect((await headersIn('production')).source).toBe('/:path*');
  });

  it('send HSTS, a Permissions-Policy and the existing headers in production', async () => {
    const {headers} = await headersIn('production');
    expect(headers['Strict-Transport-Security']).toBe('max-age=63072000; includeSubDomains');
    expect(headers['Permissions-Policy']).toBe('camera=(), microphone=(), geolocation=(), payment=(), usb=()');
    expect(headers).toMatchObject({'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Cross-Origin-Opener-Policy': 'same-origin'});
  });

  it('leave the Content-Security-Policy to proxy.ts, so a response carries only one', async () => {
    const {headers} = await headersIn('production');
    expect(headers['Content-Security-Policy']).toBeUndefined();
  });

  it('leave HSTS out in development', async () => {
    expect((await headersIn('development')).headers['Strict-Transport-Security']).toBeUndefined();
  });
});
