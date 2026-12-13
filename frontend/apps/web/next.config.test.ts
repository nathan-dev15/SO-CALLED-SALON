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
    expect(headers).toMatchObject({'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY'});
  });

  it('restrict sources, framing and form targets in production', async () => {
    const policy = (await headersIn('production')).headers['Content-Security-Policy'].split('; ');
    expect(policy).toEqual(expect.arrayContaining(["default-src 'self'", "script-src 'self' 'unsafe-inline'", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'"]));
    expect(policy.join()).not.toContain('unsafe-eval');
    expect(policy.join()).not.toContain('http');
  });

  it('leave HSTS out and allow eval in development, which React needs there', async () => {
    const {headers} = await headersIn('development');
    expect(headers['Strict-Transport-Security']).toBeUndefined();
    expect(headers['Content-Security-Policy']).toContain("'unsafe-eval'");
  });
});
