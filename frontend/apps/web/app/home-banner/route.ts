import {getHomeConfig} from '../../features/marketing/home-config';

const imageTypes = new Set(['image/jpeg', 'image/png', 'image/webp']);

// Serves the promo banner from our own origin (img-src 'self'). The address comes only from the backend.
export async function GET() {
  const {promo_banner_url: url} = await getHomeConfig();
  if (!url) return new Response(null, {status: 404});
  try {
    const image = await fetch(url, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10000)});
    const type = image.headers.get('content-type')?.split(';')[0].trim() ?? '';
    if (!image.ok || !imageTypes.has(type)) return new Response(null, {status: 404});
    return new Response(image.body, {headers: {'Content-Type': type, 'Cache-Control': 'public, max-age=60'}});
  } catch {
    return new Response(null, {status: 404});
  }
}
