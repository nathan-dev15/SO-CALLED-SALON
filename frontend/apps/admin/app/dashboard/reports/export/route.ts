import {cookies} from 'next/headers';
import {type NextRequest} from 'next/server';
import {backend} from '../../../../lib/backend';
import {cookieName, getSession} from '../../../../lib/session';

/**
 * Proxies `GET /api/v1/admin/reports/export` (CSV). The browser cannot call the backend directly: the session is
 * an httpOnly cookie and the backend needs this server's BFF key. Anyone without the reports permission gets the
 * app's own 404, so the route is indistinguishable from one that does not exist. `from`/`to` are India dates.
 */
export async function GET(request: NextRequest): Promise<Response> {
  const session = await getSession();
  if (!session || session.role !== 'SUPER_ADMIN' || !session.mfa_verified || !session.permissions.includes('super_admin.reports.read')) {
    return new Response(null, {status: 404});
  }
  const token = (await cookies()).get(cookieName)?.value;
  if (!token) return new Response(null, {status: 404});

  const query: Record<string, string> = {};
  for (const key of ['from', 'to'] as const) {
    const value = request.nextUrl.searchParams.get(key);
    if (value && /^\d{4}-\d{2}-\d{2}$/.test(value)) query[key] = value;
  }

  try {
    const response = await backend('SUPER_ADMIN_REPORTS_EXPORT_PATH', {method: 'GET', headers: {Authorization: `Bearer ${token}`}}, query);
    if (!response.ok) return new Response('Export unavailable. Try again.', {status: 502});
    const body = await response.text();
    return new Response(body, {
      status: 200,
      headers: {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': response.headers.get('content-disposition') ?? 'attachment; filename="reports.csv"',
        'Cache-Control': 'no-store',
      },
    });
  } catch {
    return new Response('Export unavailable. Try again.', {status: 502});
  }
}
