import {cookies} from 'next/headers';
import {z} from 'zod';
import {readLogoAddress} from '../../../../features/partner/branches/repository';
import {actsAs, cookieName, getSession} from '../../../../lib/session';

const imageTypes = new Set(['image/jpeg', 'image/png']);
const missing = () => new Response(null, {status: 404});

/**
 * A branch's logo from our own origin (img-src 'self'). The backend decides whether this session may read the
 * branch; the address it gives is the only one fetched.
 */
export async function GET(_request: Request, {params}: {params: Promise<{id: string}>}): Promise<Response> {
  const {id} = await params;
  if (!z.guid().safeParse(id).success) return missing();
  const token = (await cookies()).get(cookieName)?.value;
  const session = token ? await getSession() : null;
  if (!token || !session || !actsAs(session.role, 'TENANT_ADMIN') || session.must_change_password || !session.permissions.includes('tenant_admin.branches.read')) return missing();
  try {
    const address = await readLogoAddress(token, id);
    if (!address || !/^https?:\/\//.test(address)) return missing();
    const image = await fetch(address, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10_000)});
    const type = image.headers.get('content-type')?.split(';')[0]!.trim() ?? '';
    if (!image.ok || !imageTypes.has(type)) return missing();
    return new Response(image.body, {headers: {'Content-Type': type, 'Cache-Control': 'private, no-store'}});
  } catch {
    return missing();
  }
}
