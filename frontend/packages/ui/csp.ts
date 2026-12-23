/**
 * The Content-Security-Policy of both apps. Each app's proxy.ts calls it once per request: a nonce is only
 * safe when it is new every time. Next.js puts it on its own scripts, on dynamically rendered pages only.
 */
export function contentSecurityPolicy(nonce: string = btoa(crypto.randomUUID())): string {
  // React needs eval for error stacks, and the dev server injects inline styles for hot reload, in development only.
  const dev = process.env.NODE_ENV === 'development';
  const devEval = dev ? " 'unsafe-eval'" : '';
  const devStyles = dev ? " 'unsafe-inline'" : '';
  // The sites are served over HTTPS only (HSTS is on in production); this also upgrades a stray http: sub-resource.
  const upgrade = process.env.NODE_ENV === 'production' ? ['upgrade-insecure-requests'] : [];
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${devEval}`,
    `style-src 'self'${devStyles}`, // no app code writes inline styles; both apps have their own not-found page
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...upgrade,
  ].join('; ');
}
