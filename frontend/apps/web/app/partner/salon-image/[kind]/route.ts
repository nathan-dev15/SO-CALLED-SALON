import {cookies} from 'next/headers';
import {readShopProfile} from '../../../../features/partner/shop-profile/repository';
import {downloadResponse} from '../../../../features/uploads/model';
import {backend} from '../../../../lib/backend';
import {cookieName, getSession} from '../../../../lib/session';

const imageTypes = new Set(['image/jpeg', 'image/png']);
const missing = () => new Response(null, {status: 404});

/**
 * The signed-in owner's own logo or banner, from our own origin (img-src 'self'). Which file it is comes only
 * from the salon the session belongs to: nothing but the kind is taken from the browser.
 */
export async function GET(_request: Request, {params}: {params: Promise<{kind: string}>}): Promise<Response> {
  const {kind} = await params;
  if (kind !== 'logo' && kind !== 'banner') return missing();
  const token = (await cookies()).get(cookieName)?.value;
  const session = token ? await getSession() : null;
  if (!token || session?.role !== 'TENANT_ADMIN' || session.must_change_password || !session.permissions.includes('tenant_admin.salon.read')) return missing();
  const id = (await readShopProfile(token))?.[`${kind}_upload_id`];
  if (!id || !/^[A-Za-z0-9_-]{1,128}$/.test(id)) return missing();
  try {
    // The public route, because another account of the same salon may have uploaded the image.
    const link = await backend('PUBLIC_UPLOADS_PATH', {}, {}, `/${id}`);
    if (!link.ok) return missing();
    const {url} = downloadResponse.parse(await link.json());
    if (!/^https?:\/\//.test(url)) return missing();
    const image = await fetch(url, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10_000)});
    const type = image.headers.get('content-type')?.split(';')[0]!.trim() ?? '';
    if (!image.ok || !imageTypes.has(type)) return missing();
    return new Response(image.body, {headers: {'Content-Type': type, 'Cache-Control': 'private, no-store', 'Content-Security-Policy': "default-src 'none'; sandbox"}});
  } catch {
    return missing();
  }
}
