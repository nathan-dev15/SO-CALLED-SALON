import {describe, expect, it, vi} from 'vitest';
import {contentSecurityPolicy} from './csp';

const directives = (policy: string) => policy.split('; ');

describe('shared Content-Security-Policy', () => {
  it('allows only scripts that carry the nonce in production', () => {
    vi.stubEnv('NODE_ENV', 'production');
    expect(directives(contentSecurityPolicy('abc'))).toEqual([
      "default-src 'self'",
      "script-src 'self' 'nonce-abc' 'strict-dynamic'",
      "style-src 'self' 'unsafe-inline'",
      "img-src 'self' data: blob:",
      "font-src 'self'",
      "object-src 'none'",
      "base-uri 'self'",
      "form-action 'self'",
      "frame-ancestors 'none'",
      'upgrade-insecure-requests',
    ]);
  });

  it('adds eval in development only, which React needs there', () => {
    vi.stubEnv('NODE_ENV', 'development');
    const policy = directives(contentSecurityPolicy('abc'));
    expect(policy).toContain("script-src 'self' 'nonce-abc' 'strict-dynamic' 'unsafe-eval'");
    expect(policy).not.toContain('upgrade-insecure-requests'); // http://localhost must keep working
  });

  it('makes a new nonce on every call', () => {
    const nonce = () => /'nonce-([A-Za-z0-9+/=]+)'/.exec(contentSecurityPolicy())?.[1];
    const made = new Set(Array.from({length: 20}, nonce));
    expect(made.size).toBe(20);
    expect(made.has(undefined)).toBe(false);
  });
});
