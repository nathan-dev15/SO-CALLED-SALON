import type {NextConfig} from 'next';

// Next.js adds inline scripts to each page and these pages have no per-request nonce, so scripts need
// 'unsafe-inline'. The policy still blocks outside scripts, plugins, framing and foreign form targets.
function contentSecurityPolicy() {
  // React needs eval for error stacks in development only.
  const devEval = process.env.NODE_ENV === 'development' ? " 'unsafe-eval'" : '';
  return [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${devEval}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ');
}

const config: NextConfig = {
  transpilePackages: ['@salon/ui'],
  poweredByHeader: false,
  async headers() {
    const hsts = {key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains'};
    return [{source: '/:path*', headers: [
      {key: 'Content-Security-Policy', value: contentSecurityPolicy()},
      {key: 'Referrer-Policy', value: 'no-referrer'},
      {key: 'X-Content-Type-Options', value: 'nosniff'},
      {key: 'X-Frame-Options', value: 'DENY'},
      {key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=(), payment=(), usb=()'},
      ...(process.env.NODE_ENV === 'production' ? [hsts] : []),
    ]}];
  },
};
export default config;
