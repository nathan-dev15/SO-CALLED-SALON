import {NextRequest} from 'next/server';
import {describe, expect, it} from 'vitest';
import nextConfig from './next.config';
import {proxy} from './proxy';

const visit = () => proxy(new NextRequest('http://localhost:3000/discover', {headers: {'x-kept': 'yes', 'content-security-policy': "script-src *"}}));
const POLICY = 'content-security-policy';

describe('web proxy', () => {
  it('sends a policy without unsafe-inline scripts', () => {
    const scripts = visit().headers.get(POLICY)!.split('; ').find((directive) => directive.startsWith('script-src'))!;
    expect(scripts).toMatch(/^script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
    expect(scripts).not.toContain('unsafe-inline');
  });

  it('gives Next.js the same policy on the request, replacing one sent by the browser', () => {
    const response = visit();
    // NextResponse.next passes request header overrides to the renderer in x-middleware-request-* headers.
    expect(response.headers.get(`x-middleware-request-${POLICY}`)).toBe(response.headers.get(POLICY));
    expect(response.headers.get('x-middleware-request-x-kept')).toBe('yes');
  });

  it('makes a new nonce for every request', () => {
    expect(visit().headers.get(POLICY)).not.toBe(visit().headers.get(POLICY));
  });

  it.each(['/salon-image/salon-1/logo', '/partner/salon-image/banner'])('lets an uploaded image at %s do nothing, even when opened on its own', (path) => {
    expect(proxy(new NextRequest(`http://localhost:3000${path}`)).headers.get(POLICY)).toBe("default-src 'none'; sandbox");
  });

  it('is the only source of the policy, so a response never carries two', async () => {
    const fromConfig = (await nextConfig.headers!()).flatMap((rule) => rule.headers.map((header) => header.key.toLowerCase()));
    expect(fromConfig).not.toContain(POLICY);
  });
});
