import {NextRequest} from 'next/server';
import {describe, expect, it, vi} from 'vitest';
import {proxy} from './proxy';

const run = () => proxy(new NextRequest('http://localhost:3001/dashboard'));
const directives = (mode: 'production' | 'development') => {
  vi.stubEnv('NODE_ENV', mode);
  return run().headers.get('Content-Security-Policy')!.split('; ');
};
const nonceIn = (policy: string) => /'nonce-([^']+)'/.exec(policy)![1];

describe('admin Content-Security-Policy', () => {
  it('allows only scripts that carry the request nonce', () => {
    const scripts = directives('production').find((d) => d.startsWith('script-src'))!;
    expect(scripts).toMatch(/^script-src 'self' 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'$/);
  });

  it('restricts sources, framing and form targets', () => {
    expect(directives('production')).toEqual(expect.arrayContaining(["default-src 'self'", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'"]));
  });

  it('uses a new nonce for every request', () => {
    expect(nonceIn(run().headers.get('Content-Security-Policy')!)).not.toBe(nonceIn(run().headers.get('Content-Security-Policy')!));
  });

  it('passes the same policy to the renderer, which reads the nonce from it', () => {
    const response = run();
    expect(response.headers.get('x-middleware-request-content-security-policy')).toBe(response.headers.get('Content-Security-Policy'));
  });

  it('allows eval in development only', () => {
    expect(directives('development').join()).toContain("'unsafe-eval'");
    expect(directives('production').join()).not.toContain('unsafe-eval');
  });
});
