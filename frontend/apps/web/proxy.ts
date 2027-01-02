import {contentSecurityPolicy} from '@salon/ui/csp';
import {NextResponse, type NextRequest} from 'next/server';

// The Content-Security-Policy needs a fresh nonce per request, so it is set here and not in next.config.ts.
// Next.js reads the nonce from the request header and puts it on its own scripts (dynamic pages only).
// An uploaded image gets a policy that allows nothing. A policy set by its route would be replaced by the one set here.
const uploadedImage = /^\/(partner\/)?(salon|branch)-image\//;

export function proxy(request: NextRequest) {
  const policy = uploadedImage.test(request.nextUrl.pathname) ? "default-src 'none'; sandbox" : contentSecurityPolicy();
  const headers = new Headers(request.headers);
  headers.set('Content-Security-Policy', policy);
  const response = NextResponse.next({request: {headers}});
  response.headers.set('Content-Security-Policy', policy);
  return response;
}

export const config = {matcher: ['/((?!_next/static|_next/image|favicon.ico).*)']};
