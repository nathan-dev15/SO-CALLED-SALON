import {describe, expect, it, vi} from 'vitest';
import {contentSecurityPolicy} from './csp';

const directives = (policy: string) => policy.split('; ');

describe('shared Content-Security-Policy', () => {
  it('allows only scripts that carry the nonce in production', () => {
    vi.stubEnv('NODE_ENV', 'production');
    expect(directives(contentSecurityPolicy('abc'))).toEqual([
      "default-src 'self'",
      "script-src 'self' 'nonce-abc' 'strict-dynamic'",
      "style-src 'self'",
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
    expect(policy).toContain("style-src 'self' 'unsafe-inline'"); // hot reload injects styles
  });

  it('allows no inline styles in production', () => {
    vi.stubEnv('NODE_ENV', 'production');
    expect(directives(contentSecurityPolicy('abc'))).not.toContain("style-src 'self' 'unsafe-inline'");
    expect(contentSecurityPolicy('abc')).not.toContain('unsafe-inline');
  });

  it('makes a new nonce on every call', () => {
    const nonce = () => /'nonce-([A-Za-z0-9+/=]+)'/.exec(contentSecurityPolicy())?.[1];
    const made = new Set(Array.from({length: 20}, nonce));
    expect(made.size).toBe(20);
    expect(made.has(undefined)).toBe(false);
  });
});

describe('file uploads', () => {
  const connect = () => directives(contentSecurityPolicy('abc')).filter(d => d.startsWith('connect-src'));

  it('lets the browser send a file to the configured storage origin, and only its origin', () => {
    vi.stubEnv('UPLOADS_ORIGIN', 'https://files.example.test/bucket/path');
    expect(connect()).toEqual(["connect-src 'self' https://files.example.test"]);
  });

  it('adds nothing when storage is unset or not a web address', () => {
    for (const value of ['', 'not a url', "https://a.test; script-src *", 'javascript:alert(1)']) {
      vi.stubEnv('UPLOADS_ORIGIN', value);
      expect(connect()).toEqual([]);
    }
  });
});
