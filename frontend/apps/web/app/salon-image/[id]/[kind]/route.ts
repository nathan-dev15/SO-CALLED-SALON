import {imageKinds} from '../../../../features/marketplace/model';
import {getSalonImageUrl} from '../../../../features/marketplace/repository';

const imageTypes = new Set(['image/jpeg', 'image/png']);
const notFound = () => new Response(null, {status: 404});

// A listed salon's logo or banner from our own origin (img-src 'self'). The address comes only from the backend.
export async function GET(_request: Request, {params}: {params: Promise<{id: string; kind: string}>}) {
  const {id, kind: requested} = await params;
  const kind = imageKinds.find((name) => name === requested);
  const url = kind && (await getSalonImageUrl(id, kind));
  if (!url) return notFound();
  try {
    const image = await fetch(url, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10000)});
    const type = image.headers.get('content-type')?.split(';')[0].trim() ?? '';
    if (!image.ok || !imageTypes.has(type)) return notFound();
    return new Response(image.body, {headers: {'Content-Type': type, 'Cache-Control': 'public, max-age=60'}});
  } catch {
    return notFound();
  }
}
