import type {NextConfig} from 'next';

// The Content-Security-Policy is in proxy.ts because it carries a per-request nonce.
const config: NextConfig = {
  transpilePackages: ['@salon/ui'],
  poweredByHeader: false,
  // `next dev` would print the private sign-in token: in the request line of the entry page and in the arguments
  // of the signIn server action. Request lines are off altogether, so a mistyped address is not printed either.
  logging: {incomingRequests: false, serverFunctions: false},
  async headers() {
    const hsts = {key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains'};
    return [{source: '/:path*', headers: [
      {key: 'Referrer-Policy', value: 'no-referrer'},
      {key: 'X-Content-Type-Options', value: 'nosniff'},
      {key: 'X-Frame-Options', value: 'DENY'},
      {key: 'Cross-Origin-Opener-Policy', value: 'same-origin'},
      {key: 'X-Robots-Tag', value: 'noindex, nofollow'},
      {key: 'Cache-Control', value: 'no-store'},
      {key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=(), payment=(), usb=()'},
      ...(process.env.NODE_ENV === 'production' ? [hsts] : []),
    ]}];
  },
};
export default config;
