import {cookies} from 'next/headers';
import {backend} from '../../../../lib/backend';
import {cookieName, getSession} from '../../../../lib/session';

const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const bearer = (token: string) => ({Authorization: `Bearer ${token}`});

/**
 * The owner's blank Excel template to fill in and upload. Streamed from our own origin with the
 * owner's bearer token; only an owner who may write services may download it.
 */
export async function GET(): Promise<Response> {
  const token = (await cookies()).get(cookieName)?.value;
  const session = token ? await getSession() : null;
  if (!token || !session) return new Response(null, {status: 401});
  if (session.role !== 'TENANT_ADMIN' || session.must_change_password || !session.permissions.includes('tenant_admin.services.write')) {
    return new Response(null, {status: 403});
  }
  try {
    const response = await backend('TENANT_ADMIN_SERVICES_PATH', {headers: bearer(token)}, {}, '/template');
    if (!response.ok) return new Response(null, {status: response.status === 403 ? 403 : 502});
    return new Response(response.body, {
      headers: {
        'Content-Type': XLSX,
        'Content-Disposition': 'attachment; filename="services-template.xlsx"',
        'Cache-Control': 'private, no-store',
      },
    });
  } catch {
    return new Response(null, {status: 502});
  }
}
