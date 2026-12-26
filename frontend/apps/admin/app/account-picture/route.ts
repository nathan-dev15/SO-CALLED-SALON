import {cookies} from 'next/headers';
import {backend} from '../../lib/backend';
import {cookieName, getSession} from '../../lib/session';

const missing = () => new Response(null, {status: 404});

/** The signed-in Super Admin's own picture, for the header. The API answers with links, so both are followed here. */
export async function GET(): Promise<Response> {
  const token = (await cookies()).get(cookieName)?.value;
  const session = token ? await getSession() : null;
  if (!token || !session || session.role !== 'SUPER_ADMIN' || !session.mfa_verified) return missing();
  const auth = {headers: {Authorization: `Bearer ${token}`}};
  try {
    const account = await backend('SUPER_ADMIN_ACCOUNT_PATH', auth);
    const id = account.ok ? ((await account.json()) as {picture_upload_id?: unknown}).picture_upload_id : null;
    if (typeof id !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(id)) return missing();
    const link = await backend('PUBLIC_UPLOADS_PATH', auth, {}, `/${id}`);
    const url = link.ok ? ((await link.json()) as {url?: unknown}).url : null;
    if (typeof url !== 'string' || !/^https?:\/\//.test(url)) return missing();
    const image = await fetch(url, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10_000)});
    const type = image.headers.get('content-type') ?? '';
    if (!image.ok || !/^image\/(png|jpeg)$/.test(type)) return missing();
    return new Response(image.body, {headers: {'Content-Type': type, 'Cache-Control': 'private, no-store', 'Content-Security-Policy': "default-src 'none'; sandbox"}});
  } catch {
    return missing();
  }
}
