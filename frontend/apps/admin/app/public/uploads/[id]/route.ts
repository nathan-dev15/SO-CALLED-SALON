import {cookies} from 'next/headers';
import {type NextRequest} from 'next/server';
import {backend} from '../../../../lib/backend';
import {cookieName, getSession} from '../../../../lib/session';

/**
 * Previews a saved promo banner for the Settings screen. The browser cannot call the backend directly (the session
 * is an httpOnly cookie and the backend needs this server's BFF key), so this proxies `GET /public/uploads/{id}`
 * same-origin, which keeps the image under `img-src 'self'`. Only a signed-in Super Admin who may read settings
 * gets through; anyone else gets the app's own 404, indistinguishable from a route that does not exist.
 */
const ID = /^[A-Za-z0-9_-]{1,128}$/;

export async function GET(_request: NextRequest, {params}: {params: Promise<{id: string}>}): Promise<Response> {
  const {id} = await params;
  if (!ID.test(id)) return new Response(null, {status: 404});

  const session = await getSession();
  if (!session || session.role !== 'SUPER_ADMIN' || !session.mfa_verified || !session.permissions.includes('super_admin.settings.read')) {
    return new Response(null, {status: 404});
  }
  const token = (await cookies()).get(cookieName)?.value;
  if (!token) return new Response(null, {status: 404});

  try {
    const response = await backend('PUBLIC_UPLOADS_PATH', {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, {}, `/${id}`);
    if (!response.ok) return new Response(null, {status: 404});
    // The API answers with the file's permanent URL, not with the file.
    const {url} = (await response.json()) as {url?: unknown};
    if (typeof url !== 'string' || !/^https?:\/\//.test(url)) return new Response(null, {status: 404});
    const image = await fetch(url, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10_000)});
    const contentType = image.headers.get('content-type') ?? '';
    if (!image.ok || !/^image\/(png|jpeg)$/.test(contentType)) return new Response(null, {status: 404});
    return new Response(image.body, {
      status: 200,
      headers: {'Content-Type': contentType, 'Cache-Control': 'private, no-store', 'Content-Security-Policy': "default-src 'none'; sandbox"},
    });
  } catch {
    return new Response(null, {status: 502});
  }
}
