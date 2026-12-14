import {contentSecurityPolicy} from '@salon/ui/csp';
import {NextResponse, type NextRequest} from 'next/server';

// The Content-Security-Policy needs a fresh nonce per request, so it is set here and not in next.config.ts.
// Next.js reads the nonce from the request header and puts it on its own scripts (dynamic pages only).
export function proxy(request: NextRequest) {
  const policy = contentSecurityPolicy();
  const headers = new Headers(request.headers);
  headers.set('Content-Security-Policy', policy);
  const response = NextResponse.next({request: {headers}});
  response.headers.set('Content-Security-Policy', policy);
  return response;
}

export const config = {matcher: ['/((?!_next/static|_next/image|favicon.ico).*)']};
